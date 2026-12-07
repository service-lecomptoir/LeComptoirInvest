"""What a project has consumed, what it has given back, and what that means.

⚠️ « PERFORMANCE » IS THE WORD THAT HIDES THE MOST. A project that returned exactly what it
was given has earned nothing, and reporting the gross return as performance is the oldest
flattering mistake in the business. Everything below keeps capital and income apart, so that
the figure an investor is shown is the one that was actually made.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.project import Deployment, Project, ProjectReturn
from app.models.treasury import IN, OUT, BankMovement
from app.core import matching
from app.core.i18n import pick
from app.services.treasury_service import already_written, lock_movement


@dataclass(frozen=True)
class ProjectResult:
    project_id: uuid.UUID
    name: str
    status: str
    currency: str
    deployed: Decimal
    capital_returned: Decimal
    income_returned: Decimal

    @property
    def outstanding(self) -> Decimal:
        """The fund's money still inside the project.

        ⚠️ Not clamped at zero: a project that has returned MORE capital than it was given
        is either a data error or a repayment of somebody else's money, and both are things
        somebody must look at rather than see rounded away.
        """
        return self.deployed - self.capital_returned

    @property
    def gain(self) -> Decimal:
        """What was actually earned. Never the gross return."""
        return self.income_returned

    def multiple(self) -> Decimal | None:
        """Total returned over total deployed. None until something has come back.

        🔴 NONE, NOT ZERO, AND THE FIRST VERSION COVERED ONLY HALF THE CASE. It returned
        `None` while nothing was deployed — but a project funded yesterday, which has simply
        not had time to return anything, displayed « 0.00x ». Seen on screen on 18 August:
        that is exactly the « it lost everything » reading the original comment said it
        wanted to avoid, and it was worse, because it landed on a perfectly healthy project.

        A ratio of what has not arrived yet is not zero: it is UNKNOWN. And a real loss is
        already stated by the STATUS (« loss recorded ») and by `outstanding`, which exist
        for that.
        """
        if self.deployed <= 0:
            return None
        returned = self.capital_returned + self.income_returned
        if returned <= 0:
            return None
        return returned / self.deployed


async def results(db: AsyncSession) -> list[ProjectResult]:
    """Every project with what actually moved. Three queries, never one per project."""
    projects = (
        (await db.execute(select(Project).order_by(Project.name))).scalars().all()
    )
    if not projects:
        return []

    deployed: dict[uuid.UUID, Decimal] = {}
    for project_id, amount in (
        await db.execute(select(Deployment.project_id, Deployment.amount))
    ).all():
        deployed[project_id] = deployed.get(project_id, Decimal("0")) + amount

    capital: dict[uuid.UUID, Decimal] = {}
    income: dict[uuid.UUID, Decimal] = {}
    for project_id, cap, inc in (
        await db.execute(
            select(
                ProjectReturn.project_id,
                ProjectReturn.capital_amount,
                ProjectReturn.income_amount,
            )
        )
    ).all():
        capital[project_id] = capital.get(project_id, Decimal("0")) + (
            cap or Decimal("0")
        )
        income[project_id] = income.get(project_id, Decimal("0")) + (
            inc or Decimal("0")
        )

    return [
        ProjectResult(
            project_id=p.id,
            name=p.name,
            status=p.status,
            currency=p.currency,
            deployed=deployed.get(p.id, Decimal("0")),
            capital_returned=capital.get(p.id, Decimal("0")),
            income_returned=income.get(p.id, Decimal("0")),
        )
        for p in projects
    ]


async def deploy(
    db: AsyncSession,
    *,
    project: Project,
    movement: BankMovement,
    amount: Decimal,
    decided_by: str,
    note: str | None = None,
    request_key: uuid.UUID | None = None,
) -> Deployment:
    """Send money to a project, against the outgoing transfer that carried it.

    ⚠️ THE MOVEMENT MUST BE AN OUTGOING ONE. Recording a deployment against money that came
    IN would balance the treasury by counting the same euro twice, in opposite directions,
    and the total would look right.
    """
    if movement.direction != OUT:
        raise ValueError(
            pick(
                "Un déploiement s'impute sur un virement SORTANT : ce mouvement est une "
                "entrée.",
                "A deployment is attributed to an OUTGOING transfer: this movement is an "
                "incoming one.",
            )
        )
    if movement.currency != project.currency:
        raise ValueError(
            pick(
                f"Le virement est en {movement.currency} et le projet en "
                f"{project.currency}. Une conversion est un événement daté, à un cours "
                f"donné.",
                f"The transfer is in {movement.currency} and the project in "
                f"{project.currency}. A conversion is a dated event, at a stated rate.",
            )
        )
    # 🔴 THE TRANSFER IS LOCKED BEFORE ITS ROOM IS MEASURED, like every write that spends
    # it (17 Nov loop, measured on 7 Dec 2026): two deployments of 700 EUR clicked at once
    # on a transfer of 1 000 EUR each read the room before the other wrote, and both passed.
    await lock_movement(db, movement)
    written = await already_written(
        db, Deployment, request_key, Deployment.bank_movement_id == movement.id
    )
    if written is not None:
        return written
    already = (
        (
            await db.execute(
                select(Deployment.amount).where(
                    Deployment.bank_movement_id == movement.id
                )
            )
        )
        .scalars()
        .all()
    )
    remaining = movement.amount - sum(already, Decimal("0"))
    if amount > remaining:
        raise ValueError(matching.too_little_left(remaining, amount, movement.currency))

    deployment = Deployment(
        project_id=project.id,
        bank_movement_id=movement.id,
        amount=amount,
        currency=movement.currency,
        deployed_on=movement.value_date,
        decided_by=decided_by,
        note=note,
        request_key=request_key,
    )
    db.add(deployment)
    await db.flush()
    return deployment


async def record_return(
    db: AsyncSession,
    *,
    project: Project,
    movement: BankMovement,
    capital_amount: Decimal,
    income_amount: Decimal,
    note: str | None = None,
    request_key: uuid.UUID | None = None,
) -> ProjectReturn:
    """Record money coming back, split between the fund's own capital and what was earned.

    🔴 THE SPLIT IS REQUIRED, not optional. A return recorded as one figure makes the fund's
    own result uncomputable, and lets a project that merely gave the money back be shown as
    having performed.
    """
    if movement.direction != IN:
        raise ValueError(
            pick(
                "Un retour de projet s'impute sur un virement ENTRANT : ce mouvement est "
                "une sortie.",
                "A project return is attributed to an INCOMING transfer: this movement is "
                "an outgoing one.",
            )
        )
    if movement.currency != project.currency:
        raise ValueError(
            pick(
                f"Le virement est en {movement.currency} et le projet en "
                f"{project.currency}.",
                f"The transfer is in {movement.currency} and the project in "
                f"{project.currency}.",
            )
        )
    total = capital_amount + income_amount
    if total <= 0:
        raise ValueError(
            pick(
                "Un retour porte au moins un montant : capital, produit, ou les deux.",
                "A return carries at least one amount: capital, income, or both.",
            )
        )

    # 🔴 Locked before its room is measured, as a deployment (17 Nov loop, 7 Dec 2026).
    await lock_movement(db, movement)
    written = await already_written(
        db, ProjectReturn, request_key, ProjectReturn.bank_movement_id == movement.id
    )
    if written is not None:
        return written
    already = (
        await db.execute(
            select(ProjectReturn.capital_amount, ProjectReturn.income_amount).where(
                ProjectReturn.bank_movement_id == movement.id
            )
        )
    ).all()
    used = sum((c + i for c, i in already), Decimal("0"))
    if total > movement.amount - used:
        raise ValueError(
            matching.too_little_left(movement.amount - used, total, movement.currency)
        )

    returned = ProjectReturn(
        project_id=project.id,
        bank_movement_id=movement.id,
        capital_amount=capital_amount,
        income_amount=income_amount,
        currency=movement.currency,
        received_on=movement.value_date,
        note=note,
        request_key=request_key,
    )
    db.add(returned)
    await db.flush()
    return returned
