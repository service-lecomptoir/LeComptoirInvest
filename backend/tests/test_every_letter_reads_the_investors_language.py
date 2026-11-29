"""Every letter and every document addressed to an investor reads ONE answer to « in which
language », and the fund can give that answer on the investor's record.

🔴 WHAT WAS MEASURED ON 29 NOV 2026, BEFORE THIS FILE. The notice and the statement already
followed the investor rather than the manager who clicked - but « the investor's language »
was a column NOTHING could write. `InvestorIn` did not name `locale`, so Pydantic dropped it
without a word; no route changed it; no screen showed it. Most investors have no portal
account, so every one of them was written to in French: a Spanish investor registered as
Spanish by a French manager received a French demand for money, and nothing looked wrong.

🔴 AND THE CHAIN STOPPED SHORT. After « nothing said on the record » came French, never the
management company's own language: an English-speaking firm wrote French letters to every
investor it had not tagged one by one.

The order is now, in one function (`recipient_language.of_investor`):
  1. the investor's own account, once they have signed in (their own choice);
  2. the language the fund recorded on their file (« Langue des courriers »);
  3. the management company's language (its own account, once it has signed in);
  4. French.
Never the language of whoever clicks, and never a guess from a country.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime
from decimal import Decimal

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core import i18n, instruments, kyc
from app.core.landlord_kind_values import PERSON
from app.core.security import create_access_token, hash_password
from app.database import get_db
from app.main import app
from app.models.audit_log import AuditLog
from app.models.fund import Fund
from app.models.investor import Investor
from app.models.subscription import Subscription
from app.models.treasury import CapitalCall, Distribution
from app.models.user import INVESTOR, MANAGER, User
from app.services import notice_service
from tests.conftest import TEST_FIRM

CURRENCY = "EUR"
YEAR = 2026
CALLED_ON = date(2026, 1, 10)
DUE_ON = date(2026, 2, 10)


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


async def _manager(db, *, firm_id=TEST_FIRM) -> User:
    user = User(
        id=uuid.uuid4(),
        email=f"gerant-{uuid.uuid4().hex[:8]}@fonds.test",
        hashed_password=hash_password("Motdepasse-1234"),
        account_name="Meridian Capital",
        firm_id=firm_id,
        role=MANAGER,
    )
    db.add(user)
    await db.flush()
    return user


async def _firm_account(db, *, locale: str, signed_in: bool = True) -> User:
    """The account that IS the management company (`firm_id` NULL, id = the firm)."""
    firm = User(
        id=TEST_FIRM,
        email=f"societe-{uuid.uuid4().hex[:8]}@fonds.test",
        hashed_password="x",
        account_name="Meridian Capital",
        role=MANAGER,
        locale=locale,
        last_login_at=datetime.now(UTC) if signed_in else None,
    )
    db.add(firm)
    await db.flush()
    return firm


def _auth(user: User, lang: str = "fr") -> dict[str, str]:
    return {
        "Authorization": f"Bearer {create_access_token(str(user.id), user.role)}",
        # The manager who clicks reads their own language: the letter must not follow it.
        "Accept-Language": lang,
    }


async def _investor(db, *, locale: str | None, user: User | None = None) -> Investor:
    investor = Investor(
        id=uuid.uuid4(),
        kind=PERSON,
        last_name="Bernard",
        email=f"{uuid.uuid4().hex[:6]}@investisseur.test",
        kyc_status=kyc.ACCEPTED,
        locale=locale,
        user_id=user.id if user else None,
    )
    db.add(investor)
    await db.flush()
    return investor


async def _call_for(db, investor: Investor) -> CapitalCall:
    fund = Fund(id=uuid.uuid4(), name="Le Comptoir Un", currency=CURRENCY)
    db.add(fund)
    await db.flush()
    subscription = Subscription(
        id=uuid.uuid4(),
        fund_id=fund.id,
        investor_id=investor.id,
        instrument=instruments.EQUITY,
        amount=Decimal("50000"),
        currency=CURRENCY,
        signed_on=CALLED_ON,
    )
    db.add(subscription)
    await db.flush()
    call = CapitalCall(
        id=uuid.uuid4(),
        subscription_id=subscription.id,
        reference=f"LCI-2026-{uuid.uuid4().hex[:4]}",
        amount=Decimal("10000"),
        currency=CURRENCY,
        called_on=CALLED_ON,
        due_on=DUE_ON,
    )
    db.add(call)
    db.add(
        Distribution(
            id=uuid.uuid4(),
            subscription_id=subscription.id,
            capital_amount=Decimal("1000.00"),
            income_amount=Decimal("1234.56"),
            withholding_amount=Decimal("234.56"),
            currency=CURRENCY,
            decided_on=date(YEAR, 6, 1),
            paid_on=date(YEAR, 6, 15),
        )
    )
    await db.flush()
    return call


# ── The record: the fund says it, and it is kept ─────────────────────────────────────


async def test_a_spanish_investor_registered_by_a_french_manager_is_written_to_in_spanish(
    client, db
):
    """🔴 THE DEFECT AS AN INVESTOR MEETS IT. The manager reads French, registers the
    investor as Spanish-speaking, and sends the capital call: the letter is Spanish."""
    manager = await _manager(db)
    resp = await client.post(
        "/api/v1/investors",
        json={"kind": PERSON, "last_name": "García", "locale": "es"},
        headers=_auth(manager, "fr"),
    )
    assert resp.status_code == 201, resp.text
    assert resp.json()["locale"] == "es"

    investor = await db.get(Investor, uuid.UUID(resp.json()["id"]))
    call = await _call_for(db, investor)
    with i18n.use_lang("fr"):  # the manager's language, as the middleware sets it
        prepared = await notice_service.prepare(db, call=call, as_of=CALLED_ON)

    assert prepared.language == "es"
    assert "Llamado de capital" in prepared.notice.subject
    assert "Appel de fonds" not in prepared.notice.subject


async def test_the_letter_language_is_changed_on_the_record_and_journalled(client, db):
    """The language is changed after registration, and the journal says who changed it
    from what to what. Emptied, it goes back to « they never said » (NULL), not to « fr »."""
    manager = await _manager(db)
    investor = await _investor(db, locale=None)

    resp = await client.put(
        f"/api/v1/investors/{investor.id}/language",
        json={"locale": "pt-BR"},
        headers=_auth(manager),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["locale"] == "pt-BR"

    lines = (
        (
            await db.execute(
                select(AuditLog).where(
                    AuditLog.entity_type == "investors",
                    AuditLog.entity_id == str(investor.id),
                )
            )
        )
        .scalars()
        .all()
    )
    changes = [
        x.details["changes"]["locale"]
        for x in lines
        if "locale" in (x.details or {}).get("changes", {})
    ]
    assert {"old": None, "new": "pt-BR"} in changes
    assert any(x.user_email == manager.email for x in lines)

    resp = await client.put(
        f"/api/v1/investors/{investor.id}/language",
        json={"locale": None},
        headers=_auth(manager),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["locale"] is None
    await db.refresh(investor)
    assert investor.locale is None


@pytest.mark.parametrize("code", ["nl", "de", "xx"])
async def test_a_language_the_product_does_not_write_in_is_refused(client, db, code):
    """Only the product's four languages: a letter promised in Dutch would leave in
    French, and the record would say otherwise."""
    manager = await _manager(db)
    investor = await _investor(db, locale=None)

    created = await client.post(
        "/api/v1/investors",
        json={"kind": PERSON, "last_name": "Visser", "locale": code},
        headers=_auth(manager),
    )
    assert created.status_code == 422, created.text
    changed = await client.put(
        f"/api/v1/investors/{investor.id}/language",
        json={"locale": code},
        headers=_auth(manager),
    )
    assert changed.status_code == 422, changed.text


async def test_another_firm_s_investor_cannot_be_reached(client, db):
    """404, never 403: the route must not confirm that the investor exists elsewhere."""
    stranger = await _manager(db, firm_id=uuid.uuid4())
    investor = await _investor(db, locale=None)
    resp = await client.put(
        f"/api/v1/investors/{investor.id}/language",
        json={"locale": "en"},
        headers=_auth(stranger),
    )
    assert resp.status_code == 404, resp.text
    await db.refresh(investor)
    assert investor.locale is None


# ── The chain: one answer, read by every letter and document ─────────────────────────


async def test_an_investor_who_said_nothing_is_written_in_the_firm_s_language(db):
    """The fund said nothing for this investor: the letter speaks the management
    company's language, not the clicking manager's and not French by default."""
    await _firm_account(db, locale="en")
    investor = await _investor(db, locale=None)
    call = await _call_for(db, investor)

    with i18n.use_lang("es"):  # whoever clicks reads Spanish
        prepared = await notice_service.prepare(db, call=call, as_of=CALLED_ON)

    assert prepared.language == "en"
    assert "Capital call" in prepared.notice.subject


async def test_with_nothing_said_anywhere_the_letter_is_french_whatever_the_clicker_reads(
    db,
):
    """No account, nothing on the record, a firm account that never signed in (its column
    default chose nothing): French, the language the letters were written in."""
    await _firm_account(db, locale="en", signed_in=False)
    investor = await _investor(db, locale=None)
    call = await _call_for(db, investor)

    with i18n.use_lang("es"):
        prepared = await notice_service.prepare(db, call=call, as_of=CALLED_ON)

    assert prepared.language == "fr"
    assert "Appel de fonds" in prepared.notice.subject


async def test_the_record_outranks_the_firm_and_the_account_outranks_the_record(db):
    """The investor's own choice first, then what the fund recorded, then the firm."""
    from app.services import recipient_language

    await _firm_account(db, locale="en")
    on_record = await _investor(db, locale="es")
    assert await recipient_language.of_investor(db, on_record) == "es"

    account = User(
        id=uuid.uuid4(),
        email=f"lecteur-{uuid.uuid4().hex[:6]}@investisseur.test",
        hashed_password="x",
        role=INVESTOR,
        firm_id=TEST_FIRM,
        locale="pt-BR",
        last_login_at=datetime.now(UTC),
    )
    db.add(account)
    await db.flush()
    signed_in = await _investor(db, locale="es", user=account)
    assert await recipient_language.of_investor(db, signed_in) == "pt-BR"


async def test_the_statement_reads_the_same_answer(client, db):
    """The annual statement is the other thing that leaves: it reads the same chain, so an
    investor who said nothing gets the firm's language there too."""
    await _firm_account(db, locale="en")
    manager = await _manager(db)
    investor = await _investor(db, locale=None)
    await _call_for(db, investor)

    resp = await client.get(
        f"/api/v1/statements/{YEAR}?investor_id={investor.id}",
        headers=_auth(manager, "es"),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["language"] == "en"
    assert resp.json()["labels"]["title"] == f"Annual statement {YEAR}"
