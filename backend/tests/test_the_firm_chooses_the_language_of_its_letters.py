"""The management company chooses the language it writes to an investor who said nothing.

🔴 WHAT WAS MEASURED ON 29 NOV 2026, BEFORE THIS FILE. After the investor's own account and
the « Langue des courriers » of the investor's record, the chain read « the management
company's language » as the language of the company's ACCOUNT: the screen's language at its
last sign-in, or the last click on the language button. No setting of the company existed
(neither a column nor a route), so whoever signed in to the company account last, in
whatever language, decided the language of every letter to every untagged investor.

Now `users.letter_locale`, on the company's own row, set by `PUT /account/letter-language`:
  * set, it is the company's language for its letters;
  * NULL (every row on the day it lands), the fallback in force before it applies: the
    company account's language once it has signed in, then French.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.core import kyc
from app.core.landlord_kind_values import PERSON
from app.core.security import create_access_token
from app.database import get_db
from app.main import app
from app.models.audit_log import AuditLog
from app.models.investor import Investor
from app.models.user import INVESTOR, MANAGER, User
from app.services import recipient_language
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


async def _firm_account(
    db, *, locale: str = "fr", signed_in: bool = True, firm_id=TEST_FIRM
) -> User:
    """The account that IS the management company (`firm_id` NULL, id = the firm)."""
    firm = User(
        id=firm_id,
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


async def _colleague(db, *, role: str = MANAGER, firm_id=TEST_FIRM) -> User:
    """A manager of the company, who is not the company's own account."""
    user = User(
        id=uuid.uuid4(),
        email=f"gerant-{uuid.uuid4().hex[:8]}@fonds.test",
        hashed_password="x",
        firm_id=firm_id,
        role=role,
    )
    db.add(user)
    await db.flush()
    return user


def _auth(user: User, lang: str = "fr") -> dict[str, str]:
    return {
        "Authorization": f"Bearer {create_access_token(str(user.id), user.role)}",
        "Accept-Language": lang,
    }


async def _untagged_investor(db) -> Investor:
    investor = Investor(
        id=uuid.uuid4(),
        kind=PERSON,
        last_name="Bernard",
        kyc_status=kyc.ACCEPTED,
        locale=None,
    )
    db.add(investor)
    await db.flush()
    return investor


# ── The chain ─────────────────────────────────────────────────────────────────────────


async def test_the_company_s_choice_outranks_its_account_s_language(db):
    """🔴 THE DEFECT: the company account signed in last in English, the company writes in
    Spanish. The choice wins; the account's language no longer decides on its own."""
    firm = await _firm_account(db, locale="en")
    firm.letter_locale = "es"
    await db.flush()
    investor = await _untagged_investor(db)
    assert await recipient_language.of_investor(db, investor) == "es"


async def test_nothing_chosen_keeps_the_fallback_in_force_before(db):
    """NULL rewrites nothing: the company account's language, as before this setting."""
    await _firm_account(db, locale="en")
    investor = await _untagged_investor(db)
    assert await recipient_language.of_investor(db, investor) == "en"


async def test_the_choice_holds_when_the_company_account_never_signed_in(db):
    """An account that never signed in has chosen nothing; a setting has."""
    firm = await _firm_account(db, locale="en", signed_in=False)
    investor = await _untagged_investor(db)
    assert await recipient_language.of_investor(db, investor) == "fr"
    firm.letter_locale = "pt-BR"
    await db.flush()
    assert await recipient_language.of_investor(db, investor) == "pt-BR"


async def test_the_record_and_the_investor_s_account_still_come_first(db):
    """The company's choice is for an investor who said nothing, never above them."""
    firm = await _firm_account(db, locale="fr")
    firm.letter_locale = "es"
    await db.flush()
    on_record = await _untagged_investor(db)
    on_record.locale = "en"
    await db.flush()
    assert await recipient_language.of_investor(db, on_record) == "en"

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
    on_record.user_id = account.id
    await db.flush()
    assert await recipient_language.of_investor(db, on_record) == "pt-BR"


async def test_another_company_s_choice_is_never_read(db):
    """Firm B writes English; firm A chose nothing and its account never signed in: A's
    investor is written to in French, not in B's language."""
    await _firm_account(db, signed_in=False)
    other = await _firm_account(db, firm_id=uuid.uuid4())
    other.letter_locale = "en"
    await db.flush()
    investor = await _untagged_investor(db)
    assert await recipient_language.of_investor(db, investor) == "fr"


# ── The setting ───────────────────────────────────────────────────────────────────────


async def test_a_colleague_sets_it_for_the_company_and_it_is_journalled(client, db):
    """Set by any manager of the company, kept on the company's row, journalled with who
    changed it from what to what; emptied, it goes back to « not chosen », never « fr »."""
    firm = await _firm_account(db, locale="en")
    colleague = await _colleague(db)

    read = await client.get("/api/v1/account/letter-language", headers=_auth(colleague))
    assert read.status_code == 200, read.text
    assert read.json() == {"letter_locale": None, "fallback": "en"}

    resp = await client.put(
        "/api/v1/account/letter-language",
        json={"letter_locale": "es"},
        headers=_auth(colleague),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json() == {"letter_locale": "es", "fallback": "en"}
    await db.refresh(firm)
    assert firm.letter_locale == "es"
    await db.refresh(colleague)
    assert colleague.letter_locale is None

    lines = (
        (
            await db.execute(
                select(AuditLog).where(
                    AuditLog.entity_type == "users", AuditLog.entity_id == str(firm.id)
                )
            )
        )
        .scalars()
        .all()
    )
    changes = [
        x.details["changes"]["letter_locale"]
        for x in lines
        if "letter_locale" in (x.details or {}).get("changes", {})
    ]
    assert {"old": None, "new": "es"} in changes
    assert any(x.user_email == colleague.email for x in lines)

    resp = await client.put(
        "/api/v1/account/letter-language",
        json={"letter_locale": ""},
        headers=_auth(colleague),
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["letter_locale"] is None
    await db.refresh(firm)
    assert firm.letter_locale is None


@pytest.mark.parametrize("code", ["nl", "de", "xx"])
async def test_a_language_the_product_does_not_write_in_is_refused(client, db, code):
    firm = await _firm_account(db)
    resp = await client.put(
        "/api/v1/account/letter-language",
        json={"letter_locale": code},
        headers=_auth(firm),
    )
    assert resp.status_code == 422, resp.text
    await db.refresh(firm)
    assert firm.letter_locale is None


async def test_an_investor_s_login_cannot_set_it(client, db):
    """An investor's login sends nothing: the company's setting is not theirs."""
    await _firm_account(db)
    investor_login = await _colleague(db, role=INVESTOR)
    db.add(
        Investor(
            id=uuid.uuid4(),
            kind=PERSON,
            last_name="Bernard",
            kyc_status=kyc.ACCEPTED,
            user_id=investor_login.id,
        )
    )
    await db.flush()
    resp = await client.put(
        "/api/v1/account/letter-language",
        json={"letter_locale": "en"},
        headers=_auth(investor_login),
    )
    assert resp.status_code == 403, resp.text
