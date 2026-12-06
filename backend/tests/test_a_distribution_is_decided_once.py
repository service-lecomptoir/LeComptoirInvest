"""A distribution is decided once, and what it withholds is a part of what it pays.

Backlog of the 17 Nov loop, measured on 6 Dec 2026.

- THE SAME DECISION SENT TWICE WAS WRITTEN TWICE. A second click before the screen
  redrew, or a request the network replayed, recorded the whole split a second time: the
  investors were owed twice, and the next proposal counted both as already served. The
  screen now names its decision (`decision_key`, drawn once per proposal) and the server
  answers a decision it already wrote with the rows it wrote. Two decisions at once on the
  same vehicle wait for each other.
- THE WITHHOLDING WAS WRITTEN AS SENT. A negative tax (the investor « received » more than
  they earned), a tax above the income it is taken from, or a tax on a subscription that
  receives nothing in this decision: each was stored, and the investor's statement then
  showed it. It is now refused, before anything is written.
"""

from __future__ import annotations

import uuid
from datetime import timedelta
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import func, select

from app.core import instruments, kyc
from app.core.fund_time import platform_today
from app.core.security import create_access_token
from app.database import get_db
from app.main import app
from app.models.investor import Investor
from app.models.subscription import Subscription
from app.models.treasury import IN, BankMovement, Contribution, Distribution
from app.models.user import MANAGER, User
from tests.conftest import TEST_FIRM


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


async def _fund(db) -> tuple[dict, list[Subscription]]:
    """A manager and two equity subscribers, each with their money paid in."""
    manager = User(
        id=uuid.uuid4(),
        email=f"gerant-{uuid.uuid4().hex[:6]}@fonds.fr",
        hashed_password="x",
        account_name="Societe",
        role=MANAGER,
        firm_id=TEST_FIRM,
    )
    db.add(manager)
    signed = platform_today() - timedelta(days=400)
    subscriptions = []
    for name, amount in (("Alpha", "60000"), ("Beta", "40000")):
        investor = Investor(
            kind="personne", last_name=name, first_name="A", kyc_status=kyc.ACCEPTED
        )
        db.add(investor)
        await db.flush()
        subscription = Subscription(
            investor_id=investor.id,
            instrument=instruments.EQUITY,
            amount=Decimal(amount),
            currency="EUR",
            signed_on=signed,
        )
        db.add(subscription)
        movement = BankMovement(
            account_iban="FR7630006000011234567890189",
            direction=IN,
            amount=Decimal(amount),
            currency="EUR",
            value_date=signed,
        )
        db.add(movement)
        await db.flush()
        db.add(
            Contribution(
                bank_movement_id=movement.id,
                subscription_id=subscription.id,
                amount=Decimal(amount),
                currency="EUR",
            )
        )
        subscriptions.append(subscription)
    await db.flush()
    auth = {"Authorization": f"Bearer {create_access_token(str(manager.id), MANAGER)}"}
    return auth, subscriptions


def _decision(**extra) -> dict:
    today = platform_today().isoformat()
    return {
        "currency": "EUR",
        "amount": "10000",
        "as_of": today,
        "decided_on": today,
        **extra,
    }


async def _rows(db) -> int:
    return (await db.execute(select(func.count(Distribution.id)))).scalar_one()


async def test_the_same_decision_sent_twice_is_written_once(client, db):
    auth, _ = await _fund(db)
    key = str(uuid.uuid4())
    first = await client.post(
        "/api/v1/distributions", headers=auth, json=_decision(decision_key=key)
    )
    assert first.status_code == 201, first.text
    assert first.json()["decided"] == 2
    written = await _rows(db)

    again = await client.post(
        "/api/v1/distributions", headers=auth, json=_decision(decision_key=key)
    )
    assert again.status_code == 201, again.text
    assert await _rows(db) == written
    assert sorted(again.json()["ids"]) == sorted(first.json()["ids"])

    # Another decision (another key) is another decision.
    other = await client.post(
        "/api/v1/distributions",
        headers=auth,
        json=_decision(decision_key=str(uuid.uuid4())),
    )
    assert other.status_code == 201, other.text
    assert await _rows(db) == written + 2


@pytest.mark.parametrize(
    "withheld",
    [
        "-10",  # a negative tax
        "999999",  # above the income it is taken from
    ],
)
async def test_a_withholding_outside_the_income_is_refused(client, db, withheld):
    auth, subscriptions = await _fund(db)
    r = await client.post(
        "/api/v1/distributions",
        headers=auth,
        json=_decision(withholding={str(subscriptions[0].id): withheld}),
    )
    assert r.status_code == 422, r.text
    assert await _rows(db) == 0


async def test_a_withholding_on_a_subscription_paid_nothing_is_refused(client, db):
    auth, _ = await _fund(db)
    r = await client.post(
        "/api/v1/distributions",
        headers=auth,
        json=_decision(withholding={str(uuid.uuid4()): "10"}),
    )
    assert r.status_code == 422, r.text
    assert await _rows(db) == 0


async def test_a_withholding_within_the_income_is_kept(client, db):
    auth, subscriptions = await _fund(db)
    r = await client.post(
        "/api/v1/distributions",
        headers=auth,
        json=_decision(withholding={str(subscriptions[0].id): "100"}),
    )
    assert r.status_code == 201, r.text
    kept = (
        await db.execute(
            select(Distribution.withholding_amount).where(
                Distribution.subscription_id == subscriptions[0].id
            )
        )
    ).scalar_one()
    assert kept == Decimal("100")
