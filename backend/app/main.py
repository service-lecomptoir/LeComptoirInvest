"""Le Comptoir Invest — API."""

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core import audit, i18n

from app.config import get_settings

logger = logging.getLogger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    # ⚠️ NO MIGRATIONS AT STARTUP, and that is a decision taken against the sister product's
    # experience. Immo runs `upgrade head` in its lifespan and swallows the failure, so a
    # broken chain is invisible twice: no test replays it, and no alert follows it. Here the
    # schema is applied by the deployment, which fails loudly when it cannot.
    if not settings.SECRET_KEY:
        raise RuntimeError(
            "SECRET_KEY is not set: it signs the sessions and, until DATA_ENCRYPTION_KEYS "
            "is set, derives the key of investors' bank details. Refusing to start."
        )
    # The keyring is read NOW: a malformed `DATA_ENCRYPTION_KEYS` stops the start, rather
    # than surfacing on the first IBAN read as « no bank details ».
    from app.core import crypto

    crypto.keyring()

    # The first account, and only when nobody can administer yet. A failure here must not
    # stop the API: a fund that cannot be signed into is bad, a fund that will not start is
    # worse, and the reason is logged either way.
    if settings.BOOTSTRAP_MANAGER_EMAIL:
        if not settings.BOOTSTRAP_MANAGER_PASSWORD:
            logger.warning(
                "BOOTSTRAP_MANAGER_EMAIL is set without BOOTSTRAP_MANAGER_PASSWORD: "
                "no bootstrap account. A generated password would have to be logged to be "
                "of any use, and a credential in a log has stopped being a secret."
            )
        else:
            from app.database import AsyncSessionLocal
            from app.startup.bootstrap import ensure_first_manager

            try:
                async with AsyncSessionLocal() as db:
                    await ensure_first_manager(
                        db,
                        email=settings.BOOTSTRAP_MANAGER_EMAIL,
                        password=settings.BOOTSTRAP_MANAGER_PASSWORD,
                    )
            except Exception:  # noqa: BLE001
                logger.exception("The first manager could not be bootstrapped")

    # The audit journal's retention, in process. ⚠️ Two workers each start one; the
    # advisory lock in `services/audit_retention.py` makes the second a no-op.
    sweeper = None
    if settings.AUDIT_RETENTION_DAYS > 0:
        import asyncio

        from app.services.audit_retention import run_forever

        sweeper = asyncio.create_task(run_forever())
    # The space of an ended subscription, erased once its thirty days to export have run
    # out (13 Nov 2026), on Alice's day and her fresh word: once a day, only when this
    # instance is driven by Alice; an advisory lock lets one of the two workers work.
    from app.services import account_deletion_service, alice_client

    erasure_pass = None
    if alice_client.console_configured():
        import asyncio

        erasure_pass = asyncio.create_task(account_deletion_service.run_forever())
    try:
        yield
    finally:
        if erasure_pass is not None:
            erasure_pass.cancel()
        if sweeper is not None:
            sweeper.cancel()


app = FastAPI(title=settings.APP_NAME, lifespan=lifespan)


@app.middleware("http")
async def carry_the_readers_language(request, call_next):
    """Set the request's language before anything can produce a message.

    🔴 A MIDDLEWARE RATHER THAN A DEPENDENCY, because the refusals are built deep in pure
    functions that no dependency reaches: `accrual`, `eligibility`, `performance` have no
    request. The ContextVar is ambient by design, and this is the one place that fills it.

    ⚠️ IT MUST RUN BEFORE THE ROUTE, not after: a message rendered while the variable still
    holds the previous request's language is exactly the bug a per-process cache would have
    caused, one request later.
    """
    i18n.set_current_lang(
        i18n.lang_from_accept_language(request.headers.get("accept-language"))
    )
    # The audit journal's actor starts as an ADDRESS; the sign-in dependency adds the
    # account once it has loaded it. Put back in `finally`: an actor left behind would
    # stamp the next request's changes with this one's name.
    actor = audit.set_actor(ip=audit.client_address(request))
    try:
        return await call_next(request)
    finally:
        audit.reset_actor(actor)


app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"] if not settings.is_production else [],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
    # A refusal's machine code (`licence_state.ERROR_CODE_HEADER`): how the screen tells a
    # suspended firm from an expired session.
    expose_headers=["X-Error-Code"],
)


@app.get("/health")
async def health():
    """Alive AND able to reach its database.

    🔴 THE DATABASE IS PROBED, NOT ASSUMED (the owner, 14 Nov 2026). The base lives on the
    database server, through a WireGuard tunnel: a container answering « ok » over a base it
    cannot reach is a green light over a closed road. A 503 says so before a user meets a
    500, to the deployment, to Docker and to Portail360's supervision alike. Through the
    shared verdict of `app/core/database_probe.py`: five seconds at most, never one
    connection per call.
    """
    from fastapi.responses import JSONResponse

    from app.core.database_probe import database_error

    exc = await database_error()
    if exc is not None:
        return JSONResponse(
            status_code=503,
            content={
                "status": "database_unavailable",
                "app": settings.APP_NAME,
                "detail": type(exc).__name__,
            },
        )
    return {"status": "ok", "app": settings.APP_NAME}


from app.api.v1.account import router as account_router  # noqa: E402
from app.api.v1.auth import router as auth_router  # noqa: E402
from app.api.v1.billing import router as billing_router  # noqa: E402
from app.api.v1.internal_admin import router as internal_router  # noqa: E402
from app.api.v1.distributions import router as distributions_router  # noqa: E402
from app.api.v1.funds import router as funds_router  # noqa: E402
from app.api.v1.investors import router as investors_router  # noqa: E402
from app.api.v1.lookups import router as lookups_router  # noqa: E402
from app.api.v1.performance import router as performance_router  # noqa: E402
from app.api.v1.projects import router as projects_router  # noqa: E402
from app.api.v1.audience import router as audience_router  # noqa: E402
from app.api.v1.public import router as public_router  # noqa: E402
from app.api.v1.statements import router as statements_router  # noqa: E402
from app.api.v1.subscriptions import router as subscriptions_router  # noqa: E402
from app.api.v1.terms import router as terms_router  # noqa: E402
from app.api.v1.treasury import router as treasury_router  # noqa: E402
from app.api.v1.two_factor import router as two_factor_router  # noqa: E402

app.include_router(auth_router, prefix="/api/v1")
# The second factor: the second step of the sign-in and « Sécurité » (3 Nov 2026).
app.include_router(two_factor_router, prefix="/api/v1")
app.include_router(account_router, prefix="/api/v1")
app.include_router(investors_router, prefix="/api/v1")
app.include_router(subscriptions_router, prefix="/api/v1")
app.include_router(treasury_router, prefix="/api/v1")
app.include_router(funds_router, prefix="/api/v1")
app.include_router(projects_router, prefix="/api/v1")
app.include_router(distributions_router, prefix="/api/v1")
app.include_router(statements_router, prefix="/api/v1")
app.include_router(billing_router, prefix="/api/v1")
app.include_router(performance_router, prefix="/api/v1")
# The terms of use and of sale, relayed from Alice for the signed-in account.
app.include_router(terms_router, prefix="/api/v1")
# Public and throttled: a form asks it before anybody is signed in.
app.include_router(lookups_router, prefix="/api/v1")
# Public too: the plans the console sells, and the sign-up that carries one of them.
app.include_router(public_router, prefix="/api/v1")
app.include_router(audience_router, prefix="/api/v1")

# 🔴 MOUNTED AT THE ROOT, WITHOUT `/api`. The edge proxy forwards only `/api/` and
# `/health` to this backend; everything else goes to the front end, whose SPA fallback
# answers `index.html`.
# `https://invest.lecomptoir-services.com/internal/managers` therefore reaches a static page and
# never this router: it is reachable only from the Docker network, where Alice lives.
# Moving it under `/api` would publish the fund's account administration on the open
# internet, behind a single shared header. The prefix is not cosmetic.
app.include_router(internal_router)
