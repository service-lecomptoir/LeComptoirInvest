"""The `/internal` contract (Alice → Le Comptoir Invest).

🔴 MOUNTED AT THE ROOT, OUTSIDE `/api`, AND THAT IS THE SECURITY. The edge proxy forwards
only `/api/` and `/health` to this backend; everything else goes to the front end, whose
SPA fallback answers `index.html`. So `https://invest.lecomptoir-services.com/internal/managers`
reaches a static page and never this router. It is reachable only from the shared Docker
network, which is where Alice lives. Verified on 18 August 2026: the public URL answers
`text/html`, not JSON.

Moving this router under `/api` would publish the fund's account administration on the
internet behind a single shared header. The prefix is not cosmetic.

⚠️ THE SHARED KEY IS COMPARED IN CONSTANT TIME. A `==` on a secret leaks its length and
then its content, one byte at a time, to anybody who can measure a response.
"""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Header, HTTPException, Query
from pydantic import AliasChoices, BaseModel, EmailStr, Field
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi.concurrency import run_in_threadpool

from app.config import get_settings
from app.core import account_kind, audit, firm_scope
from app.core.security import (
    CONSOLE_LINK_MINUTES,
    create_console_link_token,
    create_two_factor_pending_token,
    hash_password,
    same_secret,
)
from app.database import SESSION
from app.services import password_link_service, two_factor_service
from app.models.audit_log import AuditLog
from app.models.investor import Investor
from app.models.subscription import Subscription
from app.models.user import FUND_WIDE_ROLES, MANAGER, User
from app.services import alice_client, license_service
from app.core.i18n import current_lang, pick

router = APIRouter(prefix="/internal", tags=["internal"])

#: How the journal names what the console did through the internal key.
CONSOLE_ACTOR = "console (internal key)"

#: Accounts Alice may SEE and ACT ON. The administrator is one of them.
#:
#: 🔴 THE PROTECTION GUARDS THE OUTCOME, NEVER THE ROLE. Excluding the admin from this list
#: would look prudent and be wrong in both directions: it forbids renaming an admin or
#: resetting its password — which lock nobody out — while still allowing the last *manager*
#: to be deleted, which does. `_refuse_if_last_administrator` refuses exactly the operation
#: that would leave the fund with nobody able to run it, and nothing else.
#:
#: Same shape as the sister product's `_MANAGEABLE_ROLES`, and the same lesson.
_MANAGED_ROLES: tuple[str, ...] = FUND_WIDE_ROLES

#: 🔴 THE CONSOLE'S OLD WORDS, HEARD FOR THE LENGTH OF THE CHANGEOVER. An older Alice still
#: sends a real-estate role for every account it provisions. This product refused it with a
#: 422, and that refusal blocked self-service sign-up outright. Both words mean « an account
#: that runs the business », which is `MANAGER` here, and nothing more:
#:
#:   * on creation, the account is a `MANAGER`;
#:   * on an update, the word changes NOTHING. Every account the console reaches already runs
#:     the fund, and reading « gestionnaire » as « make this a manager » would quietly demote
#:     an administrator on the next identity push.
#:
#: ⚠️ AND THEY SAY NOTHING ABOUT `account_kind`. « gestionnaire_proprio » is not « works for
#: itself »: only `acts_for` sets the kind, and without it the kind stays as it is.
_LEGACY_MANAGER_ROLES: tuple[str, ...] = ("gestionnaire", "gestionnaire_proprio")


async def require_internal_key(
    x_internal_key: str | None = Header(default=None),
) -> None:
    """🔴 `async`, AND THAT IS NOT COSMETIC.

    A synchronous dependency is run by FastAPI in a THREADPOOL, whose context is not the
    endpoint's. The ContextVar this function sets to open the cross-firm exception would
    therefore be set in a thread nobody reads, and the console would count ZERO investors
    while every screen kept working. Measured on 21 August: the guard read `{0}` where the
    installation held two.
    """
    cfg = get_settings()
    if not same_secret(x_internal_key, cfg.ALICE_INTERNAL_KEY):
        raise HTTPException(
            status_code=401,
            detail=pick("Clé interne invalide.", "Invalid internal key."),
        )

    # What comes through this door is written by the CONSOLE, not by a holder: the journal
    # says so, rather than leaving the creation of an account with no author at all.
    audit.identify(user_id=None, user_email=CONSOLE_ACTOR)

    # 🔴 THE ONE PLACE THAT READS ACROSS MANAGEMENT COMPANIES, AND IT IS NAMED.
    #
    # Every other query in this product is filtered to one firm by `core.firm_scope`,
    # whether the code that writes it thinks about it or not. The console legitimately
    # needs the whole picture: it lists the accounts it provisions and counts the
    # investors it bills, across every firm of the installation.
    #
    # ⚠️ IT IS OPENED HERE, ON THE KEY, AND NOWHERE ELSE. Attaching it to the internal key
    # means the exception cannot be reached without the console's secret; opening it in a
    # route, or by simply forgetting to establish a firm, is how an exception becomes the
    # rule. `_all_firms` is a ContextVar of THIS request's task: it does not survive it.
    _open_to_every_firm()


def _open_to_every_firm() -> None:
    """Lift the per-firm filter for the rest of this internal request."""
    firm_scope.set_unrestricted()


# ── Contract schemas ─────────────────────────────────────────────────────────────
class ManagerOut(BaseModel):
    id: uuid.UUID
    email: EmailStr
    #: The contract's JSON name stays `full_name` — Alice and the sister products speak it —
    #: while the column is `account_name`. Renaming the wire format to match a local column
    #: would break every product at once, for a reader's convenience.
    full_name: str | None = Field(default=None, validation_alias="account_name")
    role: str
    is_active: bool
    phone: str | None = None
    address: str | None = None
    zip_code: str | None = None
    city: str | None = None
    country: str | None = None
    #: ⚠️ RETURNED TOO, NOT ONLY ACCEPTED. A field written and never read back looks
    #: LOST: the console would show the record's form empty every time somebody opens it,
    #: and an operator would eventually retype what is already stored.
    company_number: str | None = None
    #: 🔴 WHO THE ACCOUNT WORKS FOR, READ BACK IN BOTH VOCABULARIES: this product's own
    #: kind with its label, and the console's `acts_for` it came from. All three are NULL
    #: for an account nobody ever qualified, which is the truth rather than a gap.
    account_kind: str | None = None
    account_kind_label: str | None = None
    acts_for: str | None = None
    created_at: datetime | None = None

    #: 🔴 THE BILLING QUANTITY, UNDER THE NAME THE PLATFORM ALREADY SPEAKS. Alice reads
    #: `managed_count` from every product and multiplies whatever exceeds the plan's
    #: limit by the overage price. The word says « property » because the first product
    #: managed properties; renaming the wire format would break four products at once for
    #: one reader's comfort. What it CARRIES is « the units this subscription is billed on ».
    #:
    #: 🔴 AND FOR A FUND, THOSE UNITS ARE INVESTORS, NOT VEHICLES. Everything this product
    #: does scales with them: a KYC file, a capital call, a notice, a reminder, an annual
    #: statement, a share of every distribution. A club deal of six people on fifty million
    #: is less work than a crowdfunding raise of four hundred on two — and billing by
    #: vehicle would charge the two the same.
    #:
    #: 🔴 IT BELONGS TO ONE MANAGEMENT COMPANY SINCE 21 AUGUST, AND THAT WAS MONEY.
    #: This product had no isolation at all: one single quantity was reported to EVERY
    #: manager account of an installation. That was exact while there was a single
    #: register; the day two firms shared an installation, each was billed for the other's
    #: investors, and nothing anywhere looked broken.
    #:
    #: 🔴 REPORTED ON THE ACCOUNT THAT IS THE FIRM, AND ON NO OTHER (8 Nov 2026). Every
    #: account of a firm reported its whole count, colleagues included: the list Alice
    #: shows carried the firm's investors once per colleague. Alice files ONE licence, the
    #: subscriber's; a colleague (`firm_id` set) answers 0, and an investor counts once.
    #: 🔴 THE GENERIC NAME, the one this platform is moving to. It pairs with Alice's
    #: registry, which already carries each product's WORD (`managed_one` /
    #: `managed_many`): this is the count of it.
    managed_count: int = 0

    model_config = {"from_attributes": True, "populate_by_name": True}


class ManagerIn(BaseModel):
    """What Alice sends when it provisions an account.

    🔴 THE FIELDS THIS PRODUCT DOES NOT KEEP ARE NAMED HERE, ON PURPOSE. Pydantic drops an
    unknown key without a word; the sister product shipped a schema that swallowed
    `real_charges` and produced NaN in production. So the landlord identity Alice pushes
    down — `owner_kind`, `owner_account_name`, `owner_company`, `owner_national_id` — is
    declared and explicitly NOT stored: a fund has no landlord, and the decision is
    readable here instead of being a field that quietly vanished.

    🔴 `acts_for` IS KEPT, TRANSLATED. Alice says who the account works for in a word
    every product shares; this product stores its own kind for it (`core.account_kind`).
    `role` is still accepted in the console's old vocabulary: see `_LEGACY_MANAGER_ROLES`.
    """

    email: EmailStr
    full_name: str | None = Field(default=None, max_length=200)
    password: str | None = Field(default=None, min_length=8)
    role: str = MANAGER
    #: « self » or « clients ». Anything else is refused with the two accepted values named,
    #: rather than stored as a kind this product does not know how to read.
    acts_for: str | None = None
    phone: str | None = Field(default=None, max_length=30)
    address: str | None = None
    zip_code: str | None = Field(default=None, max_length=20)
    city: str | None = Field(default=None, max_length=120)
    country: str | None = Field(default=None, max_length=80)
    #: 🔴 THE MANAGEMENT COMPANY'S REGISTRATION NUMBER (SIREN/SIRET in France), and this
    #: one IS kept. Not to be confused with `owner_national_id` just below, which is a
    #: LANDLORD's identity and which this product throws away: a fund has none. Two
    #: fields, two entities, and filing one as the other would put a private
    #: individual's number on a management company's record.
    #: ⚠️ BOTH NAMES, FOR THE LENGTH OF THE CHANGEOVER. The platform settled on
    #: `company_number` and the console still sends `national_id`. THE READER MOVES
    #: FIRST, always: a receiver that ignores the new name does not raise, it receives
    #: nothing -- Pydantic drops what it does not declare, and both suites stay green
    #: while the payload has changed.
    company_number: str | None = Field(
        default=None,
        max_length=40,
        validation_alias=AliasChoices("company_number", "national_id"),
    )

    # ⚠️ Received and NOT kept: a landlord identity, meaningless for a fund.
    owner_kind: str | None = None
    owner_account_name: str | None = None
    owner_company: str | None = None
    # 🔴 BOTH NAMES, FOR THE LENGTH OF THE CHANGEOVER. Immo renamed the notion to
    # `company_number`. This product THROWS the field away -- a fund has no landlord --
    # but it must still recognise it: an undeclared name is dropped in silence, and the
    # guard that checks the decision was taken deliberately would then see nothing.
    owner_national_id: str | None = Field(
        None, validation_alias=AliasChoices("owner_company_number", "owner_national_id")
    )


class ManagerUpdate(BaseModel):
    """What Alice sends when it changes an account: SOME of the fields, never all.

    🔴 EVERY FIELD OPTIONAL, INCLUDING THE E-MAIL. The update route reused the creation
    schema, whose e-mail is required: Alice sends only what its screen edited (the name, the
    telephone, the address, who the account works for) and got 422 « Field required: email »
    on every save. PDF, Compta, Syndic and BTP met the same defect on 18 September; a partial
    update is a different contract from a creation and gets its own shape.

    The landlord identity is declared here too, and NOT kept, for the reason given on
    `ManagerIn`: a name this schema does not declare is dropped without a word.
    """

    email: EmailStr | None = None
    full_name: str | None = Field(default=None, max_length=200)
    #: Absent, null, or one of the console's old words: the role does not move.
    role: str | None = None
    acts_for: str | None = None
    phone: str | None = Field(default=None, max_length=30)
    address: str | None = None
    zip_code: str | None = Field(default=None, max_length=20)
    city: str | None = Field(default=None, max_length=120)
    country: str | None = Field(default=None, max_length=80)
    company_number: str | None = Field(
        default=None,
        max_length=40,
        validation_alias=AliasChoices("company_number", "national_id"),
    )

    # ⚠️ Received and NOT kept, as on creation.
    owner_kind: str | None = None
    owner_account_name: str | None = None
    owner_company: str | None = None
    owner_national_id: str | None = Field(
        None, validation_alias=AliasChoices("owner_company_number", "owner_national_id")
    )


#: The fields Alice sends that this product does NOT keep. Named here so a guard can hold
#: the decision still, and so that adding a column one day is a single line.
IGNORED_BY_DESIGN: tuple[str, ...] = (
    "owner_kind",
    "owner_account_name",
    "owner_company",
    "owner_national_id",
)

_STORED = ("phone", "address", "zip_code", "city", "country", "company_number")


class Stats(BaseModel):
    managers: int
    active_managers: int
    users: int
    #: Fund-side figures, so Alice's dashboard shows something true about THIS product
    #: rather than a customer count that says nothing about what it does.
    investors: int
    subscriptions: int


class BlockResult(BaseModel):
    #: What was actually deactivated, which Alice keeps and hands back to `unblock`.
    #:
    #: 🔴 ALICE READS `blocked_user_ids` (8 Nov 2026). This answer said `user_ids`: Alice
    #: kept an empty list, and her `unblock` came back with nothing to restore. It is
    #: always empty now: the block switches nobody off (`licence_state` reads the licence
    #: on every request instead).
    blocked_user_ids: list[uuid.UUID]


class UnblockIn(BaseModel):
    user_ids: list[uuid.UUID]


class ResetPasswordIn(BaseModel):
    new_password: str = Field(min_length=8)


# ── Helpers ──────────────────────────────────────────────────────────────────────
def _manager_out(user: User, counted: dict) -> ManagerOut:
    """THE ONE SHAPE OF A MANAGER ON THE WIRE, for the listing, the record and the answers
    to a creation or an update alike.

    🔴 ONE SERIALIZER, BECAUSE EVERY SECOND ONE WAS WRONG. The single-record route used to
    answer `managed_count = 0` for every account, then the installation-wide total; the
    creation answered the Pydantic defaults. A field computed in one route and not another
    comes back NULL on the very account the console just wrote, in the exact shape of a
    real answer.

    `counted` is `license_service.billable_investor_counts`: one query, whatever the number
    of rows being answered. Only the account that IS the firm reports it.
    """
    return ManagerOut.model_validate(user).model_copy(
        update={
            "managed_count": counted.get(user.id, 0) if user.firm_id is None else 0,
            "account_kind_label": account_kind.label_of(user.account_kind),
            "acts_for": account_kind.acts_for_of(user.account_kind),
        }
    )


async def _one_manager_out(db: AsyncSession, user: User) -> ManagerOut:
    return _manager_out(user, await license_service.billable_investor_counts(db))


def _kind_from(acts_for: str) -> str:
    """The kind to store for the console's word, or a 422 naming the two accepted values."""
    kind = account_kind.kind_for(acts_for)
    if kind is None:
        raise HTTPException(status_code=422, detail=account_kind.refusal_for(acts_for))
    return kind


async def _managed(db: AsyncSession, manager_id: uuid.UUID) -> User:
    user = await db.get(User, manager_id)
    if user is None or user.role not in _MANAGED_ROLES:
        raise HTTPException(
            status_code=404,
            detail=pick(
                "Compte gestionnaire introuvable.", "Manager account not found."
            ),
        )
    return user


async def _refuse_if_last_administrator(db: AsyncSession, target: User) -> None:
    """Refuse the operation that would leave the fund with nobody able to run it.

    🔴 THE OUTCOME, NOT THE ROLE. Whether the account is « the admin » is beside the point:
    what must never happen is a fund whose owner is locked out of it from the outside.
    Renaming an admin, or resetting its password, does not do that and goes through.
    """
    others = await db.scalar(
        select(func.count())
        .select_from(User)
        .where(
            User.role.in_(_MANAGED_ROLES),
            User.is_active.is_(True),
            User.id != target.id,
        )
    )
    if not others:
        raise HTTPException(
            status_code=409,
            detail=(
                pick(
                    "C'est le dernier compte actif capable d'administrer ce fonds : le supprimer ou le bloquer fermerait la porte de l'extérieur, sans recours.",
                    "This is the last active account able to administer this fund: deleting or blocking it would lock the door from the outside, with no way back.",
                )
            ),
        )


# ── Managers ─────────────────────────────────────────────────────────────────────
@router.get("/managers", response_model=list[ManagerOut])
async def list_managers(
    _: None = Depends(require_internal_key), db: AsyncSession = SESSION
):
    rows = (
        (
            await db.execute(
                select(User)
                .where(User.role.in_(_MANAGED_ROLES))
                .order_by(User.created_at)
            )
        )
        .scalars()
        .all()
    )
    # 🔴 ONE COUNT PER FIRM, NO LONGER ONE FIGURE FOR EVERYBODY. See the field's note.
    counted = await license_service.billable_investor_counts(db)
    return [_manager_out(r, counted) for r in rows]


@router.get("/managers/{manager_id}", response_model=ManagerOut)
async def get_manager(
    manager_id: uuid.UUID,
    _: None = Depends(require_internal_key),
    db: AsyncSession = SESSION,
):
    # 🔴 THE SAME NUMBER AS THE LISTING, and it used to be zero here.
    # `ManagerOut.managed_count` defaults to 0, so this route answered « manages nothing »
    # for every account, in the exact shape of a real answer. Only the listing is read for
    # billing today, which is why nobody was billed wrongly — a second reader would have
    # been. Two paths to one piece of work, one of them complete: the defect this
    # repository keeps paying for. It now goes through the listing's own serializer, and
    # therefore counts THIS account's firm, not the whole installation.
    return await _one_manager_out(db, await _managed(db, manager_id))


@router.get("/billing-identity/{user_id}")
async def billing_identity(
    user_id: uuid.UUID,
    _: None = Depends(require_internal_key),
    db: AsyncSession = SESSION,
):
    """Name and e-mail of an account, WHATEVER its role, for an accounting document.

    ⚠️ NOT `get_manager`. That one answers only for a manager, which is right for current
    billing and wrong for history: an account that stops being a manager stops being
    findable, and its past invoices retroactively lose their recipient.
    """
    user = await db.get(User, user_id)
    if user is None:
        raise HTTPException(
            status_code=404, detail=pick("Compte introuvable.", "Account not found.")
        )
    return {"id": user.id, "full_name": user.account_name, "email": user.email}


@router.post("/managers", response_model=ManagerOut, status_code=201)
async def create_manager(
    data: ManagerIn,
    _: None = Depends(require_internal_key),
    db: AsyncSession = SESSION,
):
    """Alice provisions the account. This is the ONLY way a manager is born here.

    🔴 NO PASSWORD IS THE NORMAL CASE (`password_link`): the account is born unusable and
    Alice then asks `POST /managers/{id}/password-link`, whose letter lets the holder CHOOSE
    their password. A password still given (an older console) keeps the handed-over path,
    with the change forced at first sign-in.
    """
    role = MANAGER if data.role in _LEGACY_MANAGER_ROLES else data.role
    if role not in _MANAGED_ROLES:
        raise HTTPException(
            status_code=422,
            detail=pick(
                f"Rôle « {data.role} » inconnu de ce produit.",
                f"Role « {data.role} » is unknown to this product.",
            ),
        )
    kind = _kind_from(data.acts_for) if data.acts_for is not None else None

    email = data.email.lower().strip()
    already = (
        await db.execute(select(User.id).where(User.email == email))
    ).scalar_one_or_none()
    if already:
        raise HTTPException(
            status_code=409,
            detail=pick(
                "Cette adresse a déjà un compte.",
                "This address already has an account.",
            ),
        )

    user = User(
        email=email,
        hashed_password=await run_in_threadpool(hash_password, data.password)
        if data.password
        else await run_in_threadpool(password_link_service.unusable_password),
        account_name=(data.full_name or "").strip() or None,
        role=role,
        account_kind=kind,
        # A credential handed over by Alice is not the holder's yet; with none, the
        # holder chooses theirs through the link and nothing is left to change.
        must_change_password=bool(data.password),
        **{f: getattr(data, f) for f in _STORED},
    )
    db.add(user)
    await db.commit()
    await db.refresh(user)
    return await _one_manager_out(db, user)


@router.patch("/managers/{manager_id}", response_model=ManagerOut)
async def update_manager(
    manager_id: uuid.UUID,
    data: ManagerUpdate,
    _: None = Depends(require_internal_key),
    db: AsyncSession = SESSION,
):
    """Alice pushes an identity change down.

    ⚠️ Only the fields actually SENT are written. Alice calls this with
    `exclude_unset=True`, so a payload carrying one field must not blank the others —
    which is exactly what reading every attribute of the model would do.

    🔴 EVERY REFUSAL COMES BEFORE THE FIRST WRITE: an unknown word, an address another
    account holds, a role this product does not know, the last administrator demoted. A
    refusal raised halfway would leave the e-mail or the name already changed on the
    record it refused.
    """
    user = await _managed(db, manager_id)
    sent = data.model_dump(exclude_unset=True)

    kind = _kind_from(sent["acts_for"]) if sent.get("acts_for") is not None else None

    email = str(sent["email"]).lower().strip() if sent.get("email") else None
    if email is not None:
        clash = (
            await db.execute(
                select(User.id).where(User.email == email, User.id != user.id)
            )
        ).scalar_one_or_none()
        if clash:
            raise HTTPException(
                status_code=409,
                detail=pick(
                    "Cette adresse a déjà un compte.",
                    "This address already has an account.",
                ),
            )

    role = sent.get("role")
    new_role = role if role and role not in _LEGACY_MANAGER_ROLES else None
    if new_role is not None:
        if new_role not in _MANAGED_ROLES:
            raise HTTPException(
                status_code=422,
                detail=pick(
                    "Rôle inconnu de ce produit.", "Role unknown to this product."
                ),
            )
        # Demoting the last administrator is the same lock-out as deleting them.
        if new_role != user.role:
            await _refuse_if_last_administrator(db, user)

    if email is not None:
        user.email = email
    if "full_name" in sent:
        user.account_name = (sent["full_name"] or "").strip() or None
    if new_role is not None:
        user.role = new_role
    for field in _STORED:
        if field in sent:
            setattr(user, field, sent[field])
    if kind is not None:
        user.account_kind = kind

    await db.commit()
    await db.refresh(user)
    return await _one_manager_out(db, user)


@router.get("/managers/{manager_id}/deletion-hold")
async def deletion_hold(
    manager_id: uuid.UUID,
    _: None = Depends(require_internal_key),
    db: AsyncSession = SESSION,
) -> dict:
    """What would hold the deletion of this account, asked by the console BEFORE it stops
    anything (the Stripe subscription): `{code, reason}`, `code` one of the shared core's
    `HOLD_CODES`, null when nothing holds. The guards of the erasure, read only."""
    from app.core import self_delete
    from app.services.firm_purge import erasure_hold

    user = await _managed(db, manager_id)
    code = await erasure_hold(db, user)
    return {
        "code": code,
        "reason": self_delete.hold_phrase(code, current_lang()) if code else None,
    }


@router.delete("/managers/{manager_id}", status_code=204)
async def delete_manager(
    manager_id: uuid.UUID,
    _: None = Depends(require_internal_key),
    db: AsyncSession = SESSION,
):
    """Delete the account and, for the firm's root, the whole firm: THE purge of the
    erasure of an ended subscription (`account_deletion_service.delete_from_console`), held
    by the same guards.

    🔴 IT REMOVED THE ACCOUNT ROW ALONE (the owner, 14 Nov 2026: « la suppression depuis la
    console suit la purge »): the firm's funds, investors, subscriptions, money and team
    stayed, with no holder. A guard that holds answers 409, nothing deleted, with its code
    in `X-Refusal` and its sentence (the shared core's), which the console shows.

    ⚠️ `decided_by` and `attributed_by` hold an E-MAIL, not a foreign key: deleting another
    account than the root's leaves who authorised a deployment readable."""
    from app.core import self_delete
    from app.services.account_deletion_service import DeletionHeld, delete_from_console

    user = await _managed(db, manager_id)
    try:
        await delete_from_console(db, user)
    except DeletionHeld as held:
        raise HTTPException(
            status_code=409,
            detail=self_delete.hold_phrase(held.code, current_lang()),
            headers={"X-Refusal": held.code},
        ) from held


@router.post("/managers/{manager_id}/block", response_model=BlockResult)
async def block(
    manager_id: uuid.UUID,
    _: None = Depends(require_internal_key),
    db: AsyncSession = SESSION,
):
    """Alice has blocked the licence (non-payment, usually, or by hand).

    🔴 SWITCHES NOBODY OFF (the owner, 8 Nov 2026). The licence itself is read on every
    request (`licence_state.gate`): the colleagues are refused, the subscriber reaches
    « Mon abonnement » alone to settle, the investors keep their space. Writing
    `is_active = False` locked the subscriber out of the very page where they pay, and
    left the colleagues working. This route only drops the licence this process keeps in
    memory, so the block bites at the next request.

    ⚠️ THE INVESTORS ARE NEVER CONCERNED. An unpaid subscription is a dispute between the
    fund and Alice; the investors are third parties who committed money and are owed sight
    of it.
    """
    await _managed(db, manager_id)
    alice_client.invalidate_license_cache(manager_id)
    return BlockResult(blocked_user_ids=[])


@router.post("/managers/{manager_id}/unblock", status_code=204)
async def unblock(
    manager_id: uuid.UUID,
    data: UnblockIn,
    _: None = Depends(require_internal_key),
    db: AsyncSession = SESSION,
):
    """Alice lifts the block: reactivate what an earlier block deactivated.

    🔴 THE LIST COMES FROM THE CALLER, and that is the point. Reactivating « every account
    of this manager » would revive accounts somebody had disabled for their own reasons —
    a departure, a suspicion — and nobody would ever connect the two events.

    🔴 AND THE MANAGER ITSELF (8 Nov 2026). Until then `/block` switched it off and answered
    under a key Alice does not read (`user_ids` for `blocked_user_ids`): she kept an empty
    list and came back here with nothing, and the account stayed off for good. `/block`
    was the ONLY writer of `is_active = False` in this product, so a manager found switched
    off here was switched off by a block, and comes back.
    """
    user = await _managed(db, manager_id)
    alice_client.invalidate_license_cache(manager_id)
    wanted = set(data.user_ids)
    if not user.is_active:
        wanted.add(user.id)
    if not wanted:
        return
    rows = (await db.execute(select(User).where(User.id.in_(wanted)))).scalars().all()
    for row in rows:
        row.is_active = True
    await db.commit()


@router.post("/managers/{manager_id}/reset-password", status_code=204)
async def reset_password(
    manager_id: uuid.UUID,
    data: ResetPasswordIn,
    _: None = Depends(require_internal_key),
    db: AsyncSession = SESSION,
):
    """Alice hands over a new credential.

    `must_change_password` is set: a password somebody else has seen is not the holder's.
    """
    user = await _managed(db, manager_id)
    user.hashed_password = await run_in_threadpool(hash_password, data.new_password)
    user.must_change_password = True
    await db.commit()


@router.post("/managers/{manager_id}/password-link")
async def password_link(
    manager_id: uuid.UUID,
    _: None = Depends(require_internal_key),
    db: AsyncSession = SESSION,
):
    """Alice asks this product to e-mail the holder a link to choose their password: a week
    for somebody who never signed in, two hours otherwise. The letter is this product's own,
    in the holder's language and the look of their company; Alice sets nothing and mails
    nothing itself."""
    user = await _managed(db, manager_id)
    if not user.is_active:
        raise HTTPException(
            status_code=409,
            detail=pick(
                "Ce compte est bloqué : un lien de mot de passe contournerait le blocage.",
                "This account is blocked: a password link would work around the block.",
            ),
        )
    purpose = password_link_service.purpose_for(user)
    sent = await password_link_service.send_link(db, user, purpose)
    return {"email_sent": sent, "to": user.email, "purpose": purpose}


@router.post("/managers/{manager_id}/login-link")
async def login_link(
    manager_id: uuid.UUID,
    _: None = Depends(require_internal_key),
    db: AsyncSession = SESSION,
):
    """A one-shot sign-in URL, so support can see what the customer sees.

    ⚠️ A BLOCKED ACCOUNT GETS NO LINK. Otherwise the link becomes the way around the block,
    and the suspension means nothing.

    🔴 THE ACCOUNT'S SECOND FACTOR IS RESPECTED (5 Nov 2026): when it is on, the link opens no
    session but the code step of the sign-in, `/login#two_factor=<five-minute token>`. The
    console's administrator proved their own phone, not the holder's. The token travels in
    the FRAGMENT, which no browser sends to a server and no access log writes (as Le
    Comptoir Market's single sign-on).

    🔴 WITHOUT IT, A CODE, NOT A SESSION (7 Dec 2026). The link was `/login?token=<session>`:
    twelve hours of the account in the query (access logs, history, `Referer`), replayable
    at will, and in no journal. It is now `/login#console_link=<code>`: five minutes, in the
    fragment, exchanged ONCE for the session at `/auth/console-link`. The issue is written
    in the journal here, the use there.
    """
    user = await _managed(db, manager_id)
    if not user.is_active:
        raise HTTPException(
            status_code=409,
            detail=pick(
                "Ce compte est bloqué : un lien de connexion contournerait le blocage.",
                "This account is blocked: a sign-in link would work around the block.",
            ),
        )
    two_factor = await two_factor_service.is_enabled(db, user)
    await audit.record(
        db,
        "console_link.issued",
        entity_type="user",
        entity_id=user.id,
        details={"email": user.email, "two_factor": two_factor},
    )
    await db.commit()
    if two_factor:
        pending = create_two_factor_pending_token(str(user.id))
        return {
            "two_factor_required": True,
            "two_factor_token": pending,
            "url": f"/login#two_factor={pending}",
        }
    code = create_console_link_token(str(user.id))
    return {
        "two_factor_required": False,
        "expires_in": CONSOLE_LINK_MINUTES * 60,
        "url": f"/login#console_link={code}",
    }


@router.get("/stats", response_model=Stats)
async def stats(_: None = Depends(require_internal_key), db: AsyncSession = SESSION):
    """What Alice's dashboard shows for this product.

    ⚠️ The customer counts AND the fund-side figures. A console that shows « 1 gestionnaire »
    and nothing else says nothing about whether the product is being used.
    """
    managers = (
        await db.scalar(
            select(func.count()).select_from(User).where(User.role.in_(_MANAGED_ROLES))
        )
        or 0
    )
    active = (
        await db.scalar(
            select(func.count())
            .select_from(User)
            .where(User.role.in_(_MANAGED_ROLES), User.is_active.is_(True))
        )
        or 0
    )
    return Stats(
        managers=managers,
        active_managers=active,
        users=await db.scalar(select(func.count()).select_from(User)) or 0,
        investors=await db.scalar(select(func.count()).select_from(Investor)) or 0,
        subscriptions=await db.scalar(select(func.count()).select_from(Subscription))
        or 0,
    )


@router.get("/health")
async def internal_health():
    """Lets Alice tell « the product is up » from « the key is wrong »."""
    return {"status": "ok", "at": datetime.now(UTC).isoformat()}


@router.get("/audit")
async def audit_journal(
    limit: int = Query(100, ge=1, le=500),
    skip: int = Query(0, ge=0),
    action: str | None = None,
    user_email: str | None = None,
    entity_type: str | None = None,
    _: None = Depends(require_internal_key),
    db: AsyncSession = SESSION,
):
    """The audit journal, for the supervision (Portail360).

    🔴 THE HOUSE'S CONTRACT, FIELD FOR FIELD: the same nine keys and the same three filters
    as Immo, Séjour, Market and Alice, so that one screen reads every product. A key
    renamed here would show an empty column there, and nothing would fail.
    """
    query = select(AuditLog)
    if action:
        query = query.where(AuditLog.action == action)
    if user_email:
        query = query.where(AuditLog.user_email.ilike(f"%{user_email}%"))
    if entity_type:
        query = query.where(AuditLog.entity_type == entity_type)
    rows = (
        (
            await db.execute(
                query.order_by(AuditLog.created_at.desc()).offset(skip).limit(limit)
            )
        )
        .scalars()
        .all()
    )
    return [
        {
            "id": str(r.id),
            "created_at": r.created_at.isoformat() if r.created_at else None,
            "user_id": r.user_id,
            "user_email": r.user_email,
            "action": r.action,
            "entity_type": r.entity_type,
            "entity_id": r.entity_id,
            "details": r.details,
            "ip_address": r.ip_address,
        }
        for r in rows
    ]
