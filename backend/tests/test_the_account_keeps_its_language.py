"""The account keeps the language its holder reads, so a letter with no request behind it
speaks it too.

🔴 MEASURED ON 28 NOV 2026: `User.locale` was read and never written. The password link,
the second factor's letter, the deletion notice and every letter to an investor with a
portal account (`recipient_language.of_investor`, which puts the account's language FIRST)
read it, and nothing in the product ever set it: every account stayed on the column's
default, French. An English investor whose fund had recorded « en » got his capital call in
French, because the account's never-chosen « fr » outranked what the fund typed.

Held here, as the sister products and Le Comptoir Immo do it:
- a sign-in keeps the language the screen is shown in (its `Accept-Language`);
- the language button keeps the one chosen, at once (`POST /auth/me/locale`);
- an account that never signed in has chosen nothing: the fund's record decides.
"""

from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.config import get_settings
from app.core import kyc
from app.core.landlord_kind_values import PERSON
from app.core.security import hash_password
from app.database import get_db
from app.main import app
from app.models.investor import Investor
from app.models.user import INVESTOR, MANAGER, User
from app.services import recipient_language

PASSWORD = "un-mot-de-passe-long"


@pytest.fixture
async def client(db, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "SECRET_KEY", settings.SECRET_KEY or "tests-only-key")

    async def _db():
        yield db

    app.dependency_overrides[get_db] = _db
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://invest.test"
    ) as c:
        yield c
    app.dependency_overrides.pop(get_db, None)


async def _holder(db, email: str = "lecteur@cabinet.fr", role: str = MANAGER) -> User:
    user = User(
        email=email,
        hashed_password=hash_password(PASSWORD),
        account_name="Cabinet",
        role=role,
        must_change_password=False,
    )
    db.add(user)
    await db.flush()
    return user


async def _kept(db, user: User) -> str:
    """The language the account holds, read in the base (the request's writes included)."""
    return (
        await db.execute(select(User.locale).where(User.id == user.id))
    ).scalar_one()


async def _sign_in(client, email: str, lang: str = "fr") -> dict:
    r = await client.post(
        "/api/v1/auth/login",
        json={"email": email, "password": PASSWORD},
        headers={"Accept-Language": lang},
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


@pytest.mark.asyncio
async def test_a_sign_in_keeps_the_language_the_screen_is_shown_in(client, db):
    user = await _holder(db)
    await _sign_in(client, user.email, lang="en")
    assert await _kept(db, user) == "en"


@pytest.mark.asyncio
async def test_the_language_button_keeps_the_language_chosen(client, db):
    user = await _holder(db)
    bearer = await _sign_in(client, user.email, lang="fr")
    r = await client.post(
        "/api/v1/auth/me/locale", json={"locale": "en"}, headers=bearer
    )
    assert r.status_code == 200, r.text
    assert r.json() == {"locale": "en"}
    assert await _kept(db, user) == "en"


@pytest.mark.asyncio
async def test_a_language_the_product_does_not_speak_is_kept_as_its_default(client, db):
    user = await _holder(db)
    bearer = await _sign_in(client, user.email, lang="en")
    r = await client.post(
        "/api/v1/auth/me/locale", json={"locale": "xx"}, headers=bearer
    )
    assert r.status_code == 200, r.text
    assert r.json() == {"locale": "fr"}


@pytest.mark.asyncio
async def test_the_language_is_kept_only_for_whoever_is_signed_in(client):
    r = await client.post("/api/v1/auth/me/locale", json={"locale": "en"})
    assert r.status_code == 401


async def _investor(db, *, account: User | None, recorded: str | None) -> Investor:
    investor = Investor(
        id=uuid.uuid4(),
        kind=PERSON,
        last_name="Bernard",
        email="bernard@investisseur.fr",
        kyc_status=kyc.ACCEPTED,
        locale=recorded,
        user_id=account.id if account else None,
    )
    db.add(investor)
    await db.flush()
    return investor


@pytest.mark.asyncio
async def test_an_account_never_signed_in_leaves_the_language_to_the_funds_record(db):
    account = await _holder(db, email="bernard@investisseur.fr", role=INVESTOR)
    investor = await _investor(db, account=account, recorded="en")
    assert await recipient_language.of_investor(db, investor) == "en"


@pytest.mark.asyncio
async def test_the_language_the_investor_chose_outranks_the_funds_record(client, db):
    account = await _holder(db, email="bernard@investisseur.fr", role=INVESTOR)
    investor = await _investor(db, account=account, recorded="fr")
    await _sign_in(client, account.email, lang="en")
    assert await recipient_language.of_investor(db, investor) == "en"
