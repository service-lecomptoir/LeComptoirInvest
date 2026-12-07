"""The `/internal` contract, held still.

🔴 WHAT IS GUARDED HERE IS NOT « IT ANSWERS 200 ». It is the three decisions that, taken
the wrong way round, are invisible:

  * the protection is on the OUTCOME (« would this fund still be administrable? »), never on
    the role — a guard on the role forbids renaming an admin, which locks nobody out, and
    allows deleting the last manager, which locks everybody out;
  * a partial update must NOT blank the fields absent from the payload;
  * the fields Alice sends and this product does not keep are NAMED, because a schema that
    does not name a field drops it silently — that is how the sister product shipped a NaN
    to production.
"""

from __future__ import annotations

import uuid

import pytest
from httpx import ASGITransport, AsyncClient
from sqlalchemy import select

from app.api.v1.internal_admin import IGNORED_BY_DESIGN, ManagerIn, ManagerUpdate
from app.config import get_settings
from app.core.security import verify_password
from app.database import get_db
from app.main import app
from app.models.user import ADMIN, INVESTOR, MANAGER, User

KEY = "cle-interne-de-test"


@pytest.fixture
async def client(db):
    """An ASGI client bound to the test session, with the shared key configured."""
    get_settings.cache_clear()
    settings = get_settings()
    previous = settings.ALICE_INTERNAL_KEY
    settings.ALICE_INTERNAL_KEY = KEY

    async def _db():
        yield db

    app.dependency_overrides[get_db] = _db
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://invest.test"
    ) as c:
        yield c
    app.dependency_overrides.pop(get_db, None)
    settings.ALICE_INTERNAL_KEY = previous


def auth(**extra) -> dict:
    return {"X-Internal-Key": KEY, **extra}


async def _manager(db, email: str, *, role: str = MANAGER, active: bool = True) -> User:
    user = User(
        email=email,
        hashed_password="h",
        account_name="Gestion",
        role=role,
        is_active=active,
    )
    db.add(user)
    await db.flush()
    return user


class TestTheDoorIsClosed:
    async def test_no_key_is_refused(self, client):
        assert (await client.get("/internal/managers")).status_code == 401

    async def test_a_wrong_key_is_refused(self, client):
        r = await client.get("/internal/managers", headers={"X-Internal-Key": "faux"})
        assert r.status_code == 401

    async def test_a_key_with_an_accent_is_refused_not_a_crash(self, client):
        """`hmac.compare_digest` raises on two `str` holding a non-ASCII character: a
        key typed « clé » answered 500. Compared as bytes, it is a wrong key like another."""
        r = await client.get(
            "/internal/managers", headers={"X-Internal-Key": "clé".encode("latin-1")}
        )
        assert r.status_code == 401

    async def test_the_right_key_opens(self, client):
        assert (
            await client.get("/internal/managers", headers=auth())
        ).status_code == 200


class TestNothingIsSwallowedInSilence:
    async def test_the_postal_identity_alice_pushes_down_is_stored(self, client, db):
        r = await client.post(
            "/internal/managers",
            headers=auth(),
            json={
                "email": "Gestion@Fonds.FR",
                "full_name": "Gestion du fonds",
                "password": "provisoire-1234",
                "phone": "+33600000000",
                "address": "12 rue de la Bourse",
                "zip_code": "75002",
                "city": "Paris",
                "country": "France",
            },
        )
        assert r.status_code == 201, r.text
        body = r.json()
        assert body["email"] == "gestion@fonds.fr"  # normalisé, pas stocké tel quel
        assert body["full_name"] == "Gestion du fonds"
        assert body["city"] == "Paris" and body["zip_code"] == "75002"

        user = (
            await db.execute(select(User).where(User.email == "gestion@fonds.fr"))
        ).scalar_one()
        assert user.address == "12 rue de la Bourse"
        assert user.must_change_password is True
        assert verify_password("provisoire-1234", user.hashed_password)

    async def test_the_management_companys_number_survives_the_round_trip(
        self, client, db
    ):
        """🔴 WRITTEN, STORED, AND READ BACK. A field the console sends and never sees again
        looks LOST: the form would come back empty every time somebody opens the record, and
        an operator would eventually retype it. Pydantic drops an undeclared key without a
        word, and this repository has already shipped a schema that swallowed one and
        produced NaN in production.

        ⚠️ AND IT IS NOT THE LANDLORD'S NUMBER. `owner_national_id` travels in the same
        payload and is deliberately thrown away, because a fund has no landlord. Putting one
        in the other's column would file a private individual's number as a management
        company's registration.
        """
        r = await client.post(
            "/internal/managers",
            headers=auth(),
            json={
                "email": "immat@fonds.fr",
                "full_name": "Meridian Capital Partners",
                "password": "provisoire-1234",
                "company_number": "90112345600017",
                "owner_company_number": "77712345600011",
            },
        )
        assert r.status_code == 201, r.text
        assert r.json()["company_number"] == "90112345600017"

        user = (
            await db.execute(select(User).where(User.email == "immat@fonds.fr"))
        ).scalar_one()
        assert user.company_number == "90112345600017"
        assert not hasattr(user, "owner_company_number")

        listed = await client.get("/internal/managers", headers=auth())
        found = [m for m in listed.json() if m["email"] == "immat@fonds.fr"]
        assert found and found[0]["company_number"] == "90112345600017", (
            "the number is not read back in the list: the console will believe it lost"
        )

    async def test_the_old_name_is_still_accepted_while_the_console_catches_up(
        self, client, db
    ):
        """⚠️ THE READER MOVES FIRST, ALWAYS.

        The console still sends `national_id` until its own deploy lands. A receiver that
        stopped recognising it would not raise: Pydantic drops what it does not declare,
        the field would arrive empty, and BOTH suites would stay green while the number
        silently vanished from every record created in between.
        """
        r = await client.post(
            "/internal/managers",
            headers=auth(),
            json={
                "email": "ancien-nom@fonds.fr",
                "full_name": "Legacy Capital",
                "password": "provisoire-1234",
                "national_id": "90112345600017",
            },
        )
        assert r.status_code == 201, r.text
        assert r.json()["company_number"] == "90112345600017", (
            "the old name is no longer heard: the number sent by the console is dropped "
            "in silence, and nothing anywhere turns red."
        )

    async def test_the_landlord_identity_is_accepted_and_deliberately_not_stored(
        self, client, db
    ):
        """A fund has no landlord. Refusing it would break Alice; swallowing it without
        saying so is the defect. So it is accepted, ignored, and the decision is NAMED."""
        payload = {
            "email": "avec-bailleur@fonds.fr",
            "full_name": "X",
            "password": "provisoire-1234",
            **{f: "quelque chose" for f in IGNORED_BY_DESIGN},
        }
        r = await client.post("/internal/managers", headers=auth(), json=payload)
        assert r.status_code == 201
        user = (
            await db.execute(select(User).where(User.email == "avec-bailleur@fonds.fr"))
        ).scalar_one()
        for field in IGNORED_BY_DESIGN:
            assert not hasattr(user, field), (
                f"{field} is stored: the decision has changed"
            )

    async def test_who_the_account_works_for_is_heard_and_kept(self, client, db):
        """🔴 `acts_for` IS PART OF WHAT THE CONSOLE SENDS SINCE 28 SEPTEMBER, AND IT IS
        KEPT. Undeclared, Pydantic would drop it without a word and every account would
        stay « kind unknown » while both suites stayed green. Its translation is held in
        detail by `test_alice_says_who_the_account_works_for.py`."""
        assert "acts_for" in ManagerIn.model_fields
        assert "acts_for" not in IGNORED_BY_DESIGN
        r = await client.post(
            "/internal/managers",
            headers=auth(),
            json={
                "email": "qui-pour-qui@fonds.fr",
                "password": "provisoire-1234",
                "acts_for": "clients",
            },
        )
        assert r.status_code == 201, r.text
        user = (
            await db.execute(select(User).where(User.email == "qui-pour-qui@fonds.fr"))
        ).scalar_one()
        assert user.account_kind == "management_company"

    async def test_a_partial_update_does_not_blank_what_it_did_not_send(
        self, client, db
    ):
        user = await _manager(db, "patch@fonds.fr")
        user.city = "Abidjan"
        user.phone = "+2250700000000"
        await db.flush()

        r = await client.patch(
            f"/internal/managers/{user.id}",
            headers=auth(),
            json={"email": "patch@fonds.fr", "city": "Paris"},
        )
        assert r.status_code == 200
        await db.refresh(user)
        assert user.city == "Paris"
        # The field missing from the payload has not moved.
        assert user.phone == "+2250700000000"
        assert user.account_name == "Gestion"


class TestAnUpdateIsNotACreation:
    """🔴 THE UPDATE HAS ITS OWN SCHEMA. It reused the creation's, whose e-mail is required,
    and Alice -- which sends only what its screen edited -- got 422 « Field required: email »
    on every save of a name, a telephone, an address or who the account works for. PDF,
    Compta, Syndic and BTP met it on 18 September."""

    def test_nothing_is_required_on_an_update(self):
        required = [n for n, f in ManagerUpdate.model_fields.items() if f.is_required()]
        assert required == []
        assert "acts_for" in ManagerUpdate.model_fields
        for field in IGNORED_BY_DESIGN:
            assert field in ManagerUpdate.model_fields, (
                f"{field} undeclared on the update: dropped without a word"
            )

    async def test_a_partial_update_applies_only_the_fields_sent(self, client, db):
        """Exactly what Alice's screen sends on « Enregistrer »: the edited fields and no
        e-mail."""
        user = await _manager(db, "fiche@fonds.fr")
        user.city = "Abidjan"
        user.zip_code = "01 BP 1"
        user.country = "Côte d'Ivoire"
        await db.flush()

        r = await client.patch(
            f"/internal/managers/{user.id}",
            headers=auth(),
            json={
                "full_name": "Meridian Gestion",
                "phone": "+33600000001",
                "address": "4 place de la Bourse",
            },
        )
        assert r.status_code == 200, r.text
        await db.refresh(user)
        assert user.account_name == "Meridian Gestion"
        assert user.phone == "+33600000001"
        assert user.address == "4 place de la Bourse"
        # What was not sent has not moved.
        assert user.email == "fiche@fonds.fr"
        assert user.city == "Abidjan"
        assert user.zip_code == "01 BP 1"
        assert user.country == "Côte d'Ivoire"
        assert user.role == MANAGER
        assert user.account_kind is None

    async def test_acts_for_alone_changes_the_account_kind(self, client, db):
        user = await _manager(db, "pour-qui@fonds.fr")
        user.account_kind = "single_fund"
        await db.flush()

        r = await client.patch(
            f"/internal/managers/{user.id}",
            headers=auth(),
            json={"acts_for": "clients"},
        )
        assert r.status_code == 200, r.text
        assert r.json()["account_kind"] == "management_company"
        assert r.json()["acts_for"] == "clients"
        await db.refresh(user)
        assert user.account_kind == "management_company"
        assert user.account_name == "Gestion"
        assert user.email == "pour-qui@fonds.fr"

    async def test_a_refused_update_writes_nothing_it_carried(self, client, db):
        """Every refusal comes before the first write: a name sent beside an unknown role
        does not land on the record the role was refused for. The route works on this very
        object (one session), so a write made before the refusal would show here."""
        user = await _manager(db, "refus@fonds.fr")
        r = await client.patch(
            f"/internal/managers/{user.id}",
            headers=auth(),
            json={"full_name": "Autre nom", "city": "Lyon", "role": "syndic"},
        )
        assert r.status_code == 422
        assert user.account_name == "Gestion"
        assert user.city is None


class TestTheGuardProtectsTheOutcomeNotTheRole:
    async def test_the_last_active_administrator_cannot_be_deleted(self, client, db):
        user = await _manager(db, "seul@fonds.fr")
        r = await client.delete(f"/internal/managers/{user.id}", headers=auth())
        assert r.status_code == 409
        assert "dernier" in r.json()["detail"]

    async def test_blocking_the_last_administrator_locks_nobody_out(self, client, db):
        """Since 8 Nov 2026 a block switches nobody off (`licence_state` reads the licence
        on each request): the last administrator stays able to come in and settle."""
        user = await _manager(db, "seul@fonds.fr")
        r = await client.post(f"/internal/managers/{user.id}/block", headers=auth())
        assert r.status_code == 200
        await db.refresh(user)
        assert user.is_active is True

    async def test_but_they_can_be_renamed_and_have_their_password_reset(
        self, client, db
    ):
        """What a guard on the ROLE wrongly forbade: renaming locks nobody out."""
        user = await _manager(db, "seul@fonds.fr")
        assert (
            await client.patch(
                f"/internal/managers/{user.id}",
                headers=auth(),
                json={"email": "seul@fonds.fr", "full_name": "Nouveau nom"},
            )
        ).status_code == 200
        assert (
            await client.post(
                f"/internal/managers/{user.id}/reset-password",
                headers=auth(),
                json={"new_password": "un-autre-mot-de-passe"},
            )
        ).status_code == 204

    async def test_with_a_second_administrator_the_first_may_go(self, client, db):
        first = await _manager(db, "premier@fonds.fr")
        await _manager(db, "second@fonds.fr", role=ADMIN)
        assert (
            await client.delete(f"/internal/managers/{first.id}", headers=auth())
        ).status_code == 204

    async def test_an_inactive_second_account_does_not_count_as_a_way_back_in(
        self, client, db
    ):
        """A blocked account cannot administer: it does not replace the last active one."""
        user = await _manager(db, "actif@fonds.fr")
        await _manager(db, "bloque@fonds.fr", active=False)
        r = await client.delete(f"/internal/managers/{user.id}", headers=auth())
        assert r.status_code == 409

    async def test_an_investor_account_is_not_an_administrator(self, client, db):
        user = await _manager(db, "gestion@fonds.fr")
        db.add(User(email="souscripteur@fonds.fr", hashed_password="h", role=INVESTOR))
        await db.flush()
        r = await client.delete(f"/internal/managers/{user.id}", headers=auth())
        assert r.status_code == 409


class TestBlockAndUnblockAreSymmetrical:
    async def test_block_returns_exactly_what_it_deactivated(self, client, db):
        """Nothing, under the key Alice reads (`blocked_user_ids`, 8 Nov 2026)."""
        await _manager(db, "autre@fonds.fr")
        user = await _manager(db, "cible@fonds.fr")
        r = await client.post(f"/internal/managers/{user.id}/block", headers=auth())
        assert r.status_code == 200
        assert r.json()["blocked_user_ids"] == []
        await db.refresh(user)
        assert user.is_active is True

    async def test_unblock_restores_only_the_listed_accounts(self, client, db):
        await _manager(db, "autre@fonds.fr")
        user = await _manager(db, "cible@fonds.fr")
        collateral = await _manager(
            db, "desactive-pour-autre-chose@fonds.fr", active=False
        )

        await client.post(f"/internal/managers/{user.id}/block", headers=auth())
        r = await client.post(
            f"/internal/managers/{user.id}/unblock",
            headers=auth(),
            json={"user_ids": [str(user.id)]},
        )
        assert r.status_code == 204
        await db.refresh(user)
        await db.refresh(collateral)
        assert user.is_active is True
        # 🔴 The account deactivated for another reason has NOT been resurrected.
        assert collateral.is_active is False


class TestALoginLinkNeverBypassesABlock:
    async def test_a_blocked_account_gets_no_link(self, client, db):
        await _manager(db, "autre@fonds.fr")
        user = await _manager(db, "bloque@fonds.fr", active=False)
        r = await client.post(
            f"/internal/managers/{user.id}/login-link", headers=auth()
        )
        assert r.status_code == 409

    async def test_an_active_account_gets_one(self, client, db):
        user = await _manager(db, "actif@fonds.fr")
        r = await client.post(
            f"/internal/managers/{user.id}/login-link", headers=auth()
        )
        assert r.status_code == 200
        assert r.json()["url"].startswith("/login#console_link=")
        assert "token" not in r.json()


class TestBillingIdentityAnswersForFormerCustomersToo:
    async def test_it_answers_for_an_account_that_is_not_a_manager(self, client, db):
        db.add(
            User(
                email="ancien@fonds.fr",
                hashed_password="h",
                account_name="Ancien client",
                role=INVESTOR,
            )
        )
        await db.flush()
        found = (
            await db.execute(select(User).where(User.email == "ancien@fonds.fr"))
        ).scalar_one()

        r = await client.get(f"/internal/billing-identity/{found.id}", headers=auth())
        assert r.status_code == 200
        assert r.json()["full_name"] == "Ancien client"

        # Whereas the « manager » contract does not see them, and that is correct.
        assert (
            await client.get(f"/internal/managers/{found.id}", headers=auth())
        ).status_code == 404

    async def test_an_unknown_account_is_a_404_not_an_empty_answer(self, client):
        r = await client.get(
            f"/internal/billing-identity/{uuid.uuid4()}", headers=auth()
        )
        assert r.status_code == 404


class TestStatsSayWhatTheProductActuallyDoes:
    async def test_the_figures_cover_the_customers_and_the_fund(self, client, db):
        await _manager(db, "gestion@fonds.fr")
        await _manager(db, "bloque@fonds.fr", active=False)
        db.add(User(email="souscripteur@fonds.fr", hashed_password="h", role=INVESTOR))
        await db.flush()

        body = (await client.get("/internal/stats", headers=auth())).json()
        assert body["managers"] == 2
        assert body["active_managers"] == 1
        assert body["users"] == 3
        # A dashboard showing nothing but a client count says nothing about usage.
        assert "investors" in body and "subscriptions" in body


class TestTheProductRefusesWhatItCannotHonour:
    async def test_an_unknown_role_is_refused_rather_than_stored(self, client):
        r = await client.post(
            "/internal/managers",
            headers=auth(),
            json={
                "email": "x@fonds.fr",
                "password": "provisoire-1234",
                "role": "syndic",
            },
        )
        assert r.status_code == 422

    async def test_an_account_without_a_credential_is_born_unusable(self, client, db):
        """No password is the console's normal case since `password_link`: the account is
        born with a secret nobody saw, and the holder chooses theirs through the link
        (`test_a_forgotten_password_comes_back_through_a_link.py`)."""
        r = await client.post(
            "/internal/managers", headers=auth(), json={"email": "x@fonds.fr"}
        )
        assert r.status_code == 201
        user = (
            await db.execute(select(User).where(User.email == "x@fonds.fr"))
        ).scalar_one()
        assert user.must_change_password is False
        assert not verify_password("", user.hashed_password)

    async def test_a_duplicate_e_mail_is_a_conflict(self, client, db):
        await _manager(db, "deja@fonds.fr")
        r = await client.post(
            "/internal/managers",
            headers=auth(),
            json={"email": "deja@fonds.fr", "password": "provisoire-1234"},
        )
        assert r.status_code == 409
