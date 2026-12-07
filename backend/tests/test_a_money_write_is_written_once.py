"""Every write that moves money or binds the fund is written once, clicked twice or not.

Backlog of the 17 Nov loop, measured on 7 Dec 2026, after a distribution was made to be
decided once (6 Dec 2026, `decision_key`). The other writes were measured the same way:

- TWO REQUESTS AT ONCE, in two real sessions (a double click, a request replayed while
  the first is still running). A deployment and a project return measured the room left
  on their transfer without holding it: two of 700 EUR on a transfer of 1 000 EUR both
  passed. A subscription request accepted twice at once created two engagements; a loan
  converted twice at once opened two equity lines; a distribution paid twice at once was
  « paid » by both answers. Each now holds its row (the transfer, the request, the loan,
  the distribution): the second waits, then reads what the first wrote.
- THE SAME REQUEST SENT TWICE, one after the other (a second click before the screen
  redrew). A capital call, an attribution, a deployment and a project return of part of a
  transfer were each written twice: the investor was called twice, the money counted
  twice. The screen now names its request once per form (`request_key`), and the server
  answers a request it already wrote with the row it wrote.

🔴 WHY REAL SESSIONS for the first part: every other test of this suite runs in ONE
session rolled back at the end, where two writes are always one after the other. The
rows are committed, so they are erased afterwards, by id.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import timedelta
from decimal import Decimal

import pytest
from fastapi import HTTPException
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import async_sessionmaker, create_async_engine

from app.api.v1 import distributions as distributions_api
from app.api.v1 import subscriptions as subscriptions_api
from app.core import instruments, kyc
from app.core.eligibility import PROFESSIONAL
from app.core.fund_time import platform_today
from app.core.security import create_access_token
from app.database import get_db
from app.main import app
from app.models.investor import Investor
from app.models.project import Deployment, Project, ProjectReturn
from app.models.subscription import Subscription, SubscriptionRequest
from app.models.treasury import (
    IN,
    OUT,
    BankMovement,
    CapitalCall,
    Contribution,
    Distribution,
)
from app.models.user import MANAGER, User
from app.services import project_service
from tests.conftest import _ASYNC_URL, TEST_FIRM

IBAN = "FR7630006000011234567890189"


# ── Two requests at once ──────────────────────────────────────────────────────────


@pytest.fixture
async def maker(migrated_schema):
    engine = create_async_engine(
        _ASYNC_URL, connect_args={"server_settings": {"search_path": migrated_schema}}
    )
    yield async_sessionmaker(engine, expire_on_commit=False)
    await engine.dispose()


@pytest.fixture
async def committed(maker):
    """A fund committed for real: an accepted professional investor, a pending request of
    his, an open convertible loan, a project, an incoming and an outgoing transfer of 1 000
    EUR each, and a distribution decided and unpaid. All erased afterwards."""
    ids = {name: uuid.uuid4() for name in ("investor", "request", "loan", "project")}
    ids |= {name: uuid.uuid4() for name in ("in", "out", "out2", "distribution")}
    ids["manager"] = uuid.uuid4()
    today = platform_today()
    async with maker() as session:
        session.add(
            User(
                id=ids["manager"],
                email=f"gerant-{uuid.uuid4().hex[:8]}@fonds.fr",
                hashed_password="x",
                account_name="Fonds",
                role=MANAGER,
                firm_id=TEST_FIRM,
            )
        )
        session.add(
            Investor(
                id=ids["investor"],
                kind="personne",
                last_name="Concurrent",
                first_name="Clic",
                kyc_status=kyc.ACCEPTED,
                category=PROFESSIONAL,
            )
        )
        await session.flush()
        session.add_all(
            [
                SubscriptionRequest(
                    id=ids["request"],
                    investor_id=ids["investor"],
                    instrument=instruments.EQUITY,
                    amount=Decimal("5000"),
                    currency="EUR",
                    requested_on=today - timedelta(days=30),
                ),
                Subscription(
                    id=ids["loan"],
                    investor_id=ids["investor"],
                    instrument=instruments.LOAN,
                    amount=Decimal("1000"),
                    currency="EUR",
                    signed_on=today - timedelta(days=400),
                    terms={"convertible": True},
                ),
                Project(id=ids["project"], name="Résidence", currency="EUR"),
                BankMovement(
                    id=ids["in"],
                    account_iban=IBAN,
                    direction=IN,
                    amount=Decimal("1000"),
                    currency="EUR",
                    value_date=today,
                    counterparty_name="Promoteur",
                ),
                BankMovement(
                    id=ids["out"],
                    account_iban=IBAN,
                    direction=OUT,
                    amount=Decimal("1000"),
                    currency="EUR",
                    value_date=today,
                    counterparty_name="Promoteur",
                ),
                BankMovement(
                    id=ids["out2"],
                    account_iban=IBAN,
                    direction=OUT,
                    amount=Decimal("1000"),
                    currency="EUR",
                    value_date=today,
                    counterparty_name="Clic Concurrent",
                ),
            ]
        )
        await session.flush()
        session.add(
            Distribution(
                id=ids["distribution"],
                subscription_id=ids["loan"],
                capital_amount=Decimal("0"),
                income_amount=Decimal("100"),
                currency="EUR",
                decided_on=today,
            )
        )
        await session.commit()
    yield ids
    async with maker() as session:
        params = {k: v for k, v in ids.items()}
        # The journal lines of every row written, the race's own included: another test
        # reads the journal of a whole table.
        written = (
            await session.execute(
                text(
                    "SELECT id::text FROM deployments WHERE project_id = :project "
                    "UNION ALL SELECT id::text FROM project_returns "
                    "WHERE project_id = :project "
                    "UNION ALL SELECT id::text FROM subscriptions "
                    "WHERE investor_id = :investor "
                    "UNION ALL SELECT id::text FROM subscription_conversions "
                    "WHERE from_subscription_id = :loan"
                ),
                params,
            )
        ).scalars()
        await session.execute(
            text("DELETE FROM audit_logs WHERE entity_id = ANY(:ids)"),
            {"ids": [*written, *(str(v) for v in ids.values())]},
        )
        for statement in (
            "DELETE FROM distributions WHERE id = :distribution",
            "DELETE FROM deployments WHERE project_id = :project",
            "DELETE FROM project_returns WHERE project_id = :project",
            "UPDATE subscription_requests SET subscription_id = NULL WHERE id = :request",
            "DELETE FROM subscription_conversions WHERE from_subscription_id = :loan",
            "DELETE FROM subscriptions WHERE investor_id = :investor",
            "DELETE FROM subscription_requests WHERE id = :request",
            "DELETE FROM projects WHERE id = :project",
            "DELETE FROM bank_movements WHERE id IN (:in, :out, :out2)",
            "DELETE FROM investors WHERE id = :investor",
            "DELETE FROM users WHERE id = :manager",
        ):
            await session.execute(text(statement), params)
        await session.commit()


#: How long the first to finish holds its transaction open for the other.
HOLD_SECONDS = 5


async def _race(maker, work):
    """Run `work` in two sessions at once; return what each one raised, or None.

    Both sessions are connected before either starts (a connection opened late would let
    the first commit before the second reads, and the race would not be run at all). The
    first to finish holds its transaction open until the other has done its work, or
    HOLD_SECONDS have passed: without a lock both have read the same state by then; with
    one, the second waits on the lock and reads what the first committed."""
    ready = [asyncio.Event(), asyncio.Event()]
    finished = [asyncio.Event(), asyncio.Event()]

    async def one(me: int):
        async with maker() as session:
            await session.execute(text("SELECT 1"))
            await session.rollback()
            ready[me].set()
            await ready[1 - me].wait()
            try:
                await work(session, me)
            except (ValueError, HTTPException) as exc:
                finished[me].set()
                await session.rollback()
                return exc
            finished[me].set()
            try:
                await asyncio.wait_for(finished[1 - me].wait(), timeout=HOLD_SECONDS)
            except TimeoutError:
                pass
            await session.commit()
            return None

    return await asyncio.gather(one(0), one(1))


async def _scalar(maker, sql: str, **params):
    async with maker() as session:
        return (await session.execute(text(sql), params)).scalar_one()


async def test_two_deployments_never_spend_one_transfer_twice(maker, committed):
    """1 000 EUR sent, two deployments of 700 EUR clicked at once: one passes."""

    async def deploy(session, _me):
        await project_service.deploy(
            session,
            project=await session.get(Project, committed["project"]),
            movement=await session.get(BankMovement, committed["out"]),
            amount=Decimal("700"),
            decided_by="test",
        )

    outcomes = await _race(maker, deploy)
    assert sum(o is None for o in outcomes) == 1, outcomes
    spent = await _scalar(
        maker,
        "SELECT COALESCE(SUM(amount), 0) FROM deployments WHERE bank_movement_id = :m",
        m=committed["out"],
    )
    assert spent == Decimal("700")


async def test_two_returns_never_spend_one_transfer_twice(maker, committed):
    """1 000 EUR received, two returns of 700 EUR clicked at once: one passes."""

    async def record(session, _me):
        await project_service.record_return(
            session,
            project=await session.get(Project, committed["project"]),
            movement=await session.get(BankMovement, committed["in"]),
            capital_amount=Decimal("700"),
            income_amount=Decimal("0"),
        )

    outcomes = await _race(maker, record)
    assert sum(o is None for o in outcomes) == 1, outcomes
    spent = await _scalar(
        maker,
        "SELECT COALESCE(SUM(capital_amount + income_amount), 0) FROM project_returns "
        "WHERE bank_movement_id = :m",
        m=committed["in"],
    )
    assert spent == Decimal("700")


async def test_a_request_accepted_twice_at_once_binds_once(maker, committed):
    async def accept(session, _me):
        await subscriptions_api.decide(
            committed["request"],
            subscriptions_api.DecisionIn(accept=True),
            user=await session.get(User, committed["manager"]),
            db=session,
        )

    outcomes = await _race(maker, accept)
    assert sum(o is None for o in outcomes) == 1, outcomes
    engagements = await _scalar(
        maker,
        "SELECT COUNT(*) FROM subscriptions WHERE investor_id = :i AND instrument = :e",
        i=committed["investor"],
        e=instruments.EQUITY,
    )
    assert engagements == 1


async def test_a_loan_converted_twice_at_once_converts_once(maker, committed):
    async def convert(session, _me):
        await subscriptions_api.convert(
            committed["loan"],
            subscriptions_api.ConversionIn(
                converted_on=platform_today(), principal_converted=Decimal("1000")
            ),
            user=await session.get(User, committed["manager"]),
            db=session,
        )

    outcomes = await _race(maker, convert)
    assert sum(o is None for o in outcomes) == 1, outcomes
    conversions = await _scalar(
        maker,
        "SELECT COUNT(*) FROM subscription_conversions WHERE from_subscription_id = :l",
        l=committed["loan"],
    )
    assert conversions == 1


async def test_a_distribution_paid_twice_at_once_is_paid_once(maker, committed):
    """Two transfers attached to one distribution at once: one of them pays it."""

    async def pay(session, me):
        await distributions_api.pay(
            committed["distribution"],
            distributions_api.PayIn(
                bank_movement_id=committed["out"] if me == 0 else committed["out2"]
            ),
            None,
            db=session,
        )

    outcomes = await _race(maker, pay)
    assert sum(o is None for o in outcomes) == 1, outcomes


# ── The same request sent twice ───────────────────────────────────────────────────


@pytest.fixture
async def client(db):
    async def _db():
        yield db

    app.dependency_overrides[get_db] = _db
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://invest.test"
    ) as c:
        yield c
    app.dependency_overrides.pop(get_db, None)


@pytest.fixture
async def fund(db):
    """A manager, an investor committed for 10 000 EUR, a project, a transfer in and a
    transfer out of 10 000 EUR each."""
    manager = User(
        id=uuid.uuid4(),
        email=f"gerant-{uuid.uuid4().hex[:6]}@fonds.fr",
        hashed_password="x",
        account_name="Fonds",
        role=MANAGER,
        firm_id=TEST_FIRM,
    )
    db.add(manager)
    investor = Investor(
        kind="personne", last_name="Double", first_name="Clic", kyc_status=kyc.ACCEPTED
    )
    db.add(investor)
    await db.flush()
    today = platform_today()
    subscription = Subscription(
        investor_id=investor.id,
        instrument=instruments.EQUITY,
        amount=Decimal("10000"),
        currency="EUR",
        signed_on=today - timedelta(days=30),
    )
    project = Project(name="Entrepôt", currency="EUR")
    received = BankMovement(
        account_iban=IBAN,
        direction=IN,
        amount=Decimal("10000"),
        currency="EUR",
        value_date=today,
        counterparty_name="Clic Double",
    )
    sent = BankMovement(
        account_iban=IBAN,
        direction=OUT,
        amount=Decimal("10000"),
        currency="EUR",
        value_date=today,
        counterparty_name="Entrepôt",
    )
    db.add_all([subscription, project, received, sent])
    await db.flush()
    return {
        "auth": {
            "Authorization": f"Bearer {create_access_token(str(manager.id), MANAGER)}"
        },
        "subscription": subscription,
        "project": project,
        "in": received,
        "out": sent,
    }


async def _count(db, model, *where) -> int:
    return (await db.execute(select(func.count(model.id)).where(*where))).scalar_one()


async def _twice(client, auth, path: str, body: dict):
    key = str(uuid.uuid4())
    first = await client.post(path, headers=auth, json={**body, "request_key": key})
    assert first.status_code == 201, first.text
    again = await client.post(path, headers=auth, json={**body, "request_key": key})
    assert again.status_code == 201, again.text
    assert again.json()["id"] == first.json()["id"]
    # Another request (another key) is another request.
    other = await client.post(
        path, headers=auth, json={**body, "request_key": str(uuid.uuid4())}
    )
    assert other.status_code == 201, other.text
    assert other.json()["id"] != first.json()["id"]


async def test_a_capital_call_sent_twice_is_written_once(client, db, fund):
    today = platform_today()
    await _twice(
        client,
        fund["auth"],
        "/api/v1/treasury/calls",
        {
            "subscription_id": str(fund["subscription"].id),
            "amount": "2000",
            "called_on": today.isoformat(),
            "due_on": (today + timedelta(days=30)).isoformat(),
        },
    )
    assert (
        await _count(
            db, CapitalCall, CapitalCall.subscription_id == fund["subscription"].id
        )
        == 2
    )


async def test_an_attribution_sent_twice_is_written_once(client, db, fund):
    await _twice(
        client,
        fund["auth"],
        f"/api/v1/treasury/movements/{fund['in'].id}/attribute",
        {"subscription_id": str(fund["subscription"].id), "amount": "3000"},
    )
    assert (
        await _count(db, Contribution, Contribution.bank_movement_id == fund["in"].id)
        == 2
    )


async def test_a_deployment_sent_twice_is_written_once(client, db, fund):
    await _twice(
        client,
        fund["auth"],
        f"/api/v1/projects/{fund['project'].id}/deployments",
        {"bank_movement_id": str(fund["out"].id), "amount": "3000"},
    )
    assert (
        await _count(db, Deployment, Deployment.project_id == fund["project"].id) == 2
    )


async def test_a_project_return_sent_twice_is_written_once(client, db, fund):
    await _twice(
        client,
        fund["auth"],
        f"/api/v1/projects/{fund['project'].id}/returns",
        {
            "bank_movement_id": str(fund["in"].id),
            "capital_amount": "2000",
            "income_amount": "500",
        },
    )
    assert (
        await _count(db, ProjectReturn, ProjectReturn.project_id == fund["project"].id)
        == 2
    )
