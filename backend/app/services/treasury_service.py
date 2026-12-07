"""Reading a statement, proposing attributions, and recording the ones a human confirms.

This is where the pure rules of `app.core.matching` meet the database. The split is
deliberate: the rule that decides whose money a transfer is has no business knowing about
sessions, and it is tested without one.
"""

from __future__ import annotations

import uuid
from datetime import date
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import display, kyc, matching
from app.core.matching import Candidate, Proposal, propose
from app.models.investor import Investor
from app.models.subscription import Subscription
from app.models.treasury import IN, BankMovement, CapitalCall, Contribution
from app.core.i18n import pick


async def _candidates(db: AsyncSession) -> list[Candidate]:
    """Every investor, with the three things that could tie a transfer to them.

    Loaded in three queries rather than per investor: a fund with two hundred investors and
    a statement of eighty lines would otherwise issue sixteen thousand.
    """
    investors = (await db.execute(select(Investor))).scalars().all()
    calls = (
        await db.execute(
            select(
                CapitalCall.reference, CapitalCall.id, Subscription.investor_id
            ).join(Subscription, Subscription.id == CapitalCall.subscription_id)
        )
    ).all()
    by_investor: dict[uuid.UUID, dict[str, str]] = {}
    for reference, call_id, investor_id in calls:
        by_investor.setdefault(investor_id, {})[reference] = str(call_id)

    return [
        Candidate(
            investor_id=str(i.id),
            display_name=i.display_name,
            virtual_iban=i.virtual_iban,
            iban_fingerprint=i.iban_fingerprint,
            open_call_references=by_investor.get(i.id, {}),
        )
        for i in investors
    ]


async def propose_for(db: AsyncSession, movement: BankMovement) -> Proposal:
    """What this statement line probably is. A proposal, never an attribution."""
    from app.core import crypto

    candidates = await _candidates(db)
    # ⚠️ EVERY FINGERPRINT THE PAYER MAY BE STORED UNDER, not only the current one: between
    # a new data key being put first and the re-encryption pass rewriting the stored
    # fingerprints, a transfer imported must still be recognised. The current form wins.
    known = {c.iban_fingerprint for c in candidates if c.iban_fingerprint}
    forms = crypto.fingerprints(movement.counterparty_iban)
    payer = next((fp for fp in forms if fp in known), forms[0] if forms else None)
    return propose(
        received_on_iban=movement.account_iban,
        label=movement.label,
        payer_name=movement.counterparty_name,
        payer_iban_fingerprint=payer,
        amount=movement.amount,
        candidates=candidates,
    )


async def unattributed(db: AsyncSession) -> list[BankMovement]:
    """Incoming lines with nothing imputed against them yet.

    THE PILE THAT MUST STAY SHORT. Money the fund holds and cannot name is money it cannot
    deploy, cannot report, and cannot answer an investor about. Everything else in this
    module exists to keep this list empty.
    """
    attributed = select(Contribution.bank_movement_id).distinct().scalar_subquery()
    rows = await db.execute(
        select(BankMovement)
        .where(BankMovement.direction == IN, BankMovement.id.not_in(attributed))
        .order_by(BankMovement.value_date)
    )
    return list(rows.scalars().all())


async def attribute(
    db: AsyncSession,
    *,
    movement: BankMovement,
    subscription: Subscription,
    amount: Decimal,
    capital_call: CapitalCall | None,
    attributed_by: str,
    #: ⚠️ THE DAY THE CHECK IS MADE, PASSED IN. Whether an acceptance has aged out depends on
    #: a date, and a service that read the machine's own clock would answer differently for
    #: two callers in different timezones, on the same file.
    today: date,
    third_party_reason: str | None = None,
    request_key: uuid.UUID | None = None,
) -> Contribution:
    """Record that this share of this transfer belongs to this subscription.

    🔴 THE KYC VERDICT IS CHECKED HERE, at the one place money actually enters. A check on
    the screen that offers the button is a check that is missing from every other way in —
    an import, a correction, a script — and the whole point of a verdict is that it stops
    something.

    ⚠️ THE MOVEMENT IS NOT OVER-ATTRIBUTED. A transfer split across several subscriptions is
    normal; a transfer split into more than it carried is money the fund never received,
    and it would reconcile to nothing at the bank while looking perfectly balanced here.
    """
    investor = await db.get(Investor, subscription.investor_id)
    if investor is None:
        raise ValueError(
            pick(
                "Souscription sans investisseur : imputation impossible.",
                "Subscription with no investor: nothing can be attributed to it.",
            )
        )
    # 🔴 ONE HOME FOR THE RULE, and it now covers an acceptance that aged out. Reading the
    # status alone let a file whose review was three years overdue keep taking money, with
    # the due date displayed on the record the whole time.
    refusal = kyc.refusal_reason(
        status=investor.kyc_status,
        accepted_on=investor.kyc_decided_on,
        risk_level=investor.kyc_risk_level,
        today=today,
    )
    if refusal:
        raise ValueError(f"{investor.display_name} : {refusal}")
    if movement.currency != subscription.currency:
        raise ValueError(
            pick(
                f"Le virement est en {movement.currency} et la souscription en "
                f"{subscription.currency}. Une conversion est un événement daté, à un "
                f"cours donné, pas une imputation.",
                f"The transfer is in {movement.currency} and the subscription in "
                f"{subscription.currency}. A conversion is a dated event at a stated rate, "
                f"not an attribution.",
            )
        )

    # 🔴 THE TRANSFER IS LOCKED BEFORE ITS ROOM IS MEASURED. Two attributions of one
    # transfer clicked at the same moment each read the room left before the other
    # wrote, and both passed: 1 000 EUR received, 1 400 EUR attributed. The second now
    # waits for the first and measures what it left.
    await lock_movement(db, movement)
    written = await already_written(
        db, Contribution, request_key, Contribution.bank_movement_id == movement.id
    )
    if written is not None:
        return written
    already = (
        (
            await db.execute(
                select(Contribution.amount).where(
                    Contribution.bank_movement_id == movement.id
                )
            )
        )
        .scalars()
        .all()
    )
    remaining = movement.amount - sum(already, Decimal("0"))
    if amount > remaining:
        raise ValueError(matching.too_little_left(remaining, amount, movement.currency))

    # A payer who is not the investor is recorded as such rather than blocked: it is often
    # legitimate, and it is exactly what identification rules exist to surface.
    from app.core.matching import _names_agree

    is_third_party = not _names_agree(movement.counterparty_name, investor.display_name)

    contribution = Contribution(
        bank_movement_id=movement.id,
        subscription_id=subscription.id,
        capital_call_id=capital_call.id if capital_call else None,
        amount=amount,
        currency=movement.currency,
        third_party_payer=is_third_party,
        third_party_reason=third_party_reason,
        attributed_by=attributed_by,
        request_key=request_key,
    )
    db.add(contribution)
    await db.flush()
    return contribution


async def treasury_by_currency(db: AsyncSession) -> dict[str, Decimal]:
    """The invariant, evaluated. One balance per currency, never a single total.

    A figure mixing euros and CFA francs is not a treasury: it is a number that is a balance
    nowhere, and it looks plausible because it sums real amounts.
    """

    out: dict[str, Decimal] = {}
    rows = await db.execute(
        select(BankMovement.currency, BankMovement.direction, BankMovement.amount)
    )
    for currency, direction, amount in rows.all():
        sign = Decimal("1") if direction == IN else Decimal("-1")
        out[currency] = out.get(currency, Decimal("0")) + sign * amount
    return out


def _qualified(line, rank: int) -> str:
    """A reference made specific to ONE line: its own, plus its day, amount and rank."""
    tail = f"#{line.value_date:%Y%m%d}#{line.amount}#{rank}"
    return f"{line.external_id[: 120 - len(tail)]}{tail}"


def _same_line(movement: BankMovement, line) -> bool:
    return (
        movement.value_date == line.value_date
        and movement.amount == line.amount
        and movement.direction == line.direction
    )


async def record_lines(db: AsyncSession, lines) -> tuple[list[BankMovement], int]:
    """Record statement lines, skipping the ones already known. Returns (created, known).

    ONE CODE FOR BOTH WAYS IN, the lines typed and the bank's own file.

    🔴 A REFERENCE IS NOT AN IDENTITY. A bank with no reference to give writes
    `NOTPROVIDED` (ISO 20022), and an `EndToEndId` is whatever the payer typed, often the
    same each month. Read as an identity, the second transfer carrying it was counted
    « already known » and never reached the treasury (17 Nov 2026, the pattern measured on
    Le Comptoir Compta and Syndic). A reference already carried by a movement of another
    day, amount or direction, or by an earlier line of the same file, is made specific to
    its line: day, amount and rank in the file. A line already imported is recognised as
    before, so re-importing a file still creates nothing.
    """
    created: list[BankMovement] = []
    known = 0
    seen_in_file: set[str] = set()
    for rank, line in enumerate(lines, 1):
        reference = line.external_id
        if reference:
            existing = (
                (
                    await db.execute(
                        select(BankMovement).where(
                            BankMovement.account_iban == line.account_iban,
                            BankMovement.external_id == reference,
                        )
                    )
                )
                .scalars()
                .first()
            )
            if reference in seen_in_file or (
                existing is not None and not _same_line(existing, line)
            ):
                reference = _qualified(line, rank)
                existing = (
                    (
                        await db.execute(
                            select(BankMovement).where(
                                BankMovement.account_iban == line.account_iban,
                                BankMovement.external_id == reference,
                            )
                        )
                    )
                    .scalars()
                    .first()
                )
            seen_in_file.add(line.external_id)
            if existing is not None:
                known += 1
                continue
        movement = BankMovement(
            account_iban=line.account_iban,
            external_id=reference,
            direction=line.direction,
            amount=line.amount,
            currency=line.currency,
            value_date=line.value_date,
            label=line.label,
            counterparty_name=line.counterparty_name,
            counterparty_iban=line.counterparty_iban,
        )
        db.add(movement)
        created.append(movement)
        # Flushed at once, so the next line of the same file finds it.
        await db.flush()
    return created, known


async def lock_movement(db: AsyncSession, movement: BankMovement) -> None:
    """Hold this transfer's row until the transaction ends.

    Every write that spends the room left on a transfer (an attribution, a distribution
    paid out of it) takes this lock first, so two of them never measure the same room.
    """
    await db.execute(
        select(BankMovement.id).where(BankMovement.id == movement.id).with_for_update()
    )


async def already_written(
    db: AsyncSession, model, request_key: uuid.UUID | None, *where
):
    """The row a request already wrote under its key, or None (a new request, or one that
    named no key).

    🔴 ONE WRITE PER REQUEST (17 Nov loop, measured on 7 Dec 2026). The screen names each
    request once per form (`request_key`): sent twice (a second click before the screen
    redrew, a request the network replayed), a call, an attribution, a deployment or a
    project return was written twice, and the money counted twice. Asked AFTER the lock of
    the row the write spends (the transfer, the subscription): the same request sent twice
    at once waits for the first, then finds what it wrote."""
    if request_key is None:
        return None
    return (
        (
            await db.execute(
                select(model).where(model.request_key == request_key, *where)
            )
        )
        .scalars()
        .first()
    )


async def next_call_reference(db: AsyncSession) -> str:
    """A reference no open call already carries.

    The database's unique index is what makes a collision impossible; this loop only makes
    it improbable enough that the index never has to fire.
    """
    from app.core import references

    for _ in range(10):
        candidate = references.generate()
        exists = (
            await db.execute(
                select(CapitalCall.id).where(CapitalCall.reference == candidate)
            )
        ).first()
        if exists is None:
            return candidate
    raise RuntimeError("No free reference could be generated after ten attempts.")


async def open_call(
    db: AsyncSession,
    *,
    subscription: Subscription,
    amount: Decimal,
    due_on: date,
    called_on: date,
    request_key: uuid.UUID | None = None,
) -> CapitalCall:
    """Ask an investor for part of what they committed.

    ⚠️ A CALL IS NOT MONEY, and this function creates no contribution. It creates a demand
    with a reference on it; the money arrives later, on a statement, and is attributed then.

    🔴 NEVER CALLS MORE THAN WHAT REMAINS COMMITTED, AND THE CEILING LIVES HERE. It was
    measured in the route, without a lock: two calls opened at the same moment each read
    what had been called before the other wrote, and together asked an investor for more
    than they committed. The subscription is now locked before the ceiling is read.
    """
    await db.execute(
        select(Subscription.id)
        .where(Subscription.id == subscription.id)
        .with_for_update()
    )
    written = await already_written(
        db, CapitalCall, request_key, CapitalCall.subscription_id == subscription.id
    )
    if written is not None:
        return written
    already = sum(
        (
            await db.execute(
                select(CapitalCall.amount).where(
                    CapitalCall.subscription_id == subscription.id
                )
            )
        )
        .scalars()
        .all(),
        Decimal("0"),
    )
    if already + amount > subscription.amount:
        cur = subscription.currency
        raise ValueError(
            pick(
                f"L'engagement est de {display.amount(subscription.amount, cur)} et "
                f"{display.amount(already, cur)} ont déjà été appelés : il ne reste que "
                f"{display.amount(subscription.amount - already, cur)} à appeler.",
                f"The commitment is {display.amount(subscription.amount, cur)} and "
                f"{display.amount(already, cur)} has already been called: only "
                f"{display.amount(subscription.amount - already, cur)} is left to call.",
            )
        )
    call = CapitalCall(
        subscription_id=subscription.id,
        reference=await next_call_reference(db),
        amount=amount,
        currency=subscription.currency,
        called_on=called_on,
        due_on=due_on,
        request_key=request_key,
    )
    db.add(call)
    await db.flush()
    return call
