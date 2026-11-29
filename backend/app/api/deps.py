"""Who is asking, and what they are allowed to see.

🔴 SCOPING IS A RULE OF THE API, NEVER A HABIT OF THE SCREENS. An investor portal that
fetches the fund's data and filters it in the browser has already sent it. `investor_scope`
is what every read passes through, and it answers with an investor id or with « the whole
fund » — there is no third answer, and no endpoint decides for itself.
"""

import uuid

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import audit
from app.core.firm_scope import (
    DERIVED_TABLES,
    SCOPED_TABLES,
    firm_of,
    owns,
    set_current_firm,
)
from app.core.security import opens_a_session, read_access_token
from app.database import SESSION
from app.models.investor import Investor
from app.models.user import User
from app.services import licence_state, session_service
from app.core.i18n import pick


async def current_user(
    request: Request,
    authorization: str | None = Header(default=None),
    db: AsyncSession = SESSION,
) -> User:
    if not authorization or not authorization.lower().startswith("bearer "):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            pick("Authentification requise.", "Sign in required."),
        )
    claims = read_access_token(authorization.split(" ", 1)[1])
    # 🔴 A SESSION TOKEN, AND NO OTHER (3 Nov 2026). The password link and the second step
    # of the sign-in are signed with the same key and name the same account: without
    # `opens_a_session` the intermediate token of the second factor, given for the
    # password alone, would open every door, and a password link presented as a bearer
    # did until then (measured: `/auth/me` answered 200 to one).
    if not claims or not claims.get("sub") or not opens_a_session(claims):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            pick("Session expirée ou invalide.", "Session expired or invalid."),
        )
    if await session_service.is_closed(db, claims):
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            pick("Session expirée ou invalide.", "Session expired or invalid."),
        )
    user = await db.get(User, uuid.UUID(claims["sub"]))
    if user is None or not user.is_active:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            pick("Compte inactif.", "This account is inactive."),
        )

    # 🔴 THE FIRM'S LICENCE, ON EVERY REQUEST (the owner, 8 Nov 2026). A colleague of a
    # suspended or ended firm is refused here, mid-session as at the sign-in; its subscriber
    # keeps « Mon abonnement » and nothing else, suspended or ended alike (9 Nov 2026); the
    # investors are not concerned. Once it ended, its subscriber still READS for thirty days,
    # to export (terms of sale, 7.4).
    user.licence_held = await licence_state.gate(
        user, reading=request.method in ("GET", "HEAD")
    )
    if user.licence_held and not licence_state.held_subscriber_may_reach(
        request.url.path
    ):
        raise licence_state.held_subscriber_refusal(
            user.licence_held, user.licence_export_until
        )

    # 🔴 THE MANAGEMENT COMPANY IS ESTABLISHED HERE, AND NOWHERE ELSE.
    #
    # From this line on, EVERY query touching a fund, a project, an investor or a bank
    # movement is filtered by `core.firm_scope`, whether the place that writes it thinks
    # about it or not. That is what makes a leak structurally impossible rather than
    # dependent on sixty-eight correct `where` clauses.
    #
    # ⚠️ A ContextVar SET INSIDE THE REQUEST'S TASK DOES NOT LEAK into the others: each
    # FastAPI request runs in its own task with its own copy of the context. In TESTS there
    # is no task per request, and an autouse fixture puts the value back -- this product has
    # already paid for a leaked ContextVar once, on the reader's language.
    set_current_firm(firm_of(user))
    # The journal's actor gets its name HERE, where the account is loaded: the token only
    # carries an id, and a journal of ids is one nobody can read.
    audit.identify(user_id=user.id, user_email=user.email)
    return user


async def current_manager(user: User = Depends(current_user)) -> User:
    if not user.sees_whole_fund:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            pick(
                "Réservé à la gestion du fonds.", "Restricted to the fund's management."
            ),
        )
    return user


async def mine_or_404(db: AsyncSession, model, ident, not_found: str):
    """The row of `model` named `ident`, if it belongs to the caller's firm; 404 otherwise.

    🔴 THE ONE WAY A ROUTE LOADS A FIRM'S ROW BY IDENTIFIER (guard:
    `tests_unit/test_a_route_loads_a_firms_row_only_through_the_loader.py`). An identifier
    comes from the request: a path, a query string, a body. Whoever sends it may have
    guessed it, or read it at their former employer.

    ⚠️ A QUERY, NEVER `Session.get()`. `get` answers from the identity map without asking
    the database, so the per-firm filter injected into every query never sees it: a row of
    another firm already read in the same session would be handed over. A SELECT always
    reaches the database, with the filter, whatever the session holds. A root row (fund,
    investor, project, bank movement) is then asked once more, out loud
    (`firm_scope.owns`): if the filter were ever lifted, this line still answers.

    ⚠️ 404 AND NEVER 403: « forbidden » would confirm the row exists on the installation,
    which a competitor should not learn by changing one character of an address. And never
    an empty 200 either, which reads as « nothing there » and lets the request carry on
    with the rest of its body.

    `not_found` is the sentence of the route (« Investisseur introuvable. »), already said
    in the reader's language.
    """
    table = model.__tablename__
    if table not in SCOPED_TABLES and table not in DERIVED_TABLES:
        # A programming error, never a request's: an account or a session is not a row
        # of a firm, and passing one here would answer 404 for a reason nobody can find.
        raise TypeError(f"{model.__name__} does not belong to a firm")
    row = (
        await db.execute(select(model).where(model.id == ident))
    ).scalar_one_or_none()
    if row is None or (table in SCOPED_TABLES and not owns(row)):
        raise HTTPException(status.HTTP_404_NOT_FOUND, not_found)
    return row


async def investor_scope(
    user: User = Depends(current_user), db: AsyncSession = SESSION
) -> uuid.UUID | None:
    """The investor this caller is confined to, or None for « the whole fund ».

    ⚠️ AN INVESTOR ACCOUNT WITH NO INVESTOR RECORD SEES NOTHING, and is refused rather than
    shown everything. The failure mode of a scoping rule must be « too little », never « the
    fund's entire register », and an unlinked account is exactly the state a mistake creates.
    """
    if user.sees_whole_fund:
        return None
    found = (
        await db.execute(
            select(Investor.id).where(Investor.user_id == user.id).limit(1)
        )
    ).scalar_one_or_none()
    if found is None:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            pick(
                "Ce compte n'est rattaché à aucun investisseur : rien à afficher.",
                "This account is attached to no investor: there is nothing to show.",
            ),
        )
    return found
