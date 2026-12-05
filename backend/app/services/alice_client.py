"""What this product asks Alice, and nothing more.

🔴 THE DIRECTION MATTERS. `api/v1/internal_admin.py` is what Alice calls HERE, to create
and manage accounts. This module is the other way round: what the fund manager's own
screen asks Alice about *their* subscription. The two never share a key holder and never
share a route prefix, and confusing them would let a fund manager reach the console's
administration contract.

🔴 EVERY CALL IS FAIL-SOFT BY DESIGN, and that is a product decision, not laziness. Alice
being unreachable must never stop a fund from being run: the subscription screen degrades
to "unknown", it does not take the application down with it. The one exception is a
payment action, where a silent failure would be worse than an error: a manager who thinks
they paid and did not is a support case, an error message is a retry.
"""

from __future__ import annotations

import logging
import ssl
import time
from datetime import date
from functools import cache
from typing import Any
from uuid import UUID

import certifi
import httpx

from app.config import get_settings
from app.core.i18n import pick
from app.services.platform_contact import OR_WRITE

logger = logging.getLogger(__name__)

#: Read calls are short: the screen waits on them. Payment calls get longer, because a
#: Stripe session is created upstream and a timeout there loses a real intent.
_READ_TIMEOUT = 5.0
_ACTION_TIMEOUT = 15.0
#: A lookup waits on a register the console itself asks (the national company search is
#: the slow one): longer than a read, and still short enough for a form being typed.
_LOOKUP_TIMEOUT = 8.0
#: 🔴 A SIGN-UP WAITS LONGER THAN ANY OTHER CALL, because the console does real work before
#: it answers: it asks THIS product whether the address already has an account
#: (`GET /internal/managers`), files the request and sends the confirmation e-mail. On a
#: loaded host that took more than 15 s in the customer recipe of 30 Sept 2026, and the
#: prospect was told « not recorded » of a request the console went on to answer.
_SIGNUP_TIMEOUT = 30.0


@cache
def _tls() -> ssl.SSLContext:
    """The trust store, read ONCE for the life of the process.

    🔴 `httpx.AsyncClient()` without `verify` builds a new SSL context each time, and that
    reads and parses the whole CA bundle SYNCHRONOUSLY, inside the event loop, even for a
    plain `http://` call. Measured in the customer recipe of 30 Sept 2026: 3.5 s per call to
    the console on a loaded machine (0.1 s for the console itself), during which the worker
    answered nobody. One context serves every client; the bundle does not change while the
    process lives. Guard: `tests_unit/test_the_event_loop_is_never_held.py`.
    """
    return ssl.create_default_context(cafile=certifi.where())


def _target() -> tuple[str, dict[str, str]] | None:
    """The console URL and its key, or None when this instance is not driven by Alice.

    ⚠️ AN UNCONFIGURED INSTANCE IS A LEGITIMATE STATE. A local run, or a fund hosted on
    its own, has no console: the subscription screen must then say "no subscription
    managed here", not show an error that suggests a breakdown.
    """
    cfg = get_settings()
    if not cfg.ALICE_URL or not cfg.ALICE_API_KEY:
        return None
    return cfg.ALICE_URL.rstrip("/"), {"X-Internal-Key": cfg.ALICE_API_KEY}


class AliceUnavailable(RuntimeError):
    """Raised only where silence would be misread as success."""


class AliceRefused(AliceUnavailable):
    """Alice answered, and refused: a business refusal written for the subscriber.

    A 4xx other than 401, 403 and 404. `status` is hers, `refusal` her `X-Refusal` header
    (`terms_cgv`, `terms_dpa` on a Checkout asked before the terms were accepted). Still an
    `AliceUnavailable`, so a caller that only cares whether the call went through keeps
    one `except`.
    """

    def __init__(self, sentence: str, status: int, refusal: str | None = None) -> None:
        super().__init__(sentence)
        self.status = status
        self.refusal = refusal


def billing_unavailable() -> str:
    """🔴 THE ONE SENTENCE FOR AN ALICE THAT CANNOT SERVE (the owner, 8 Nov 2026): her key
    refused (401/403), her insides (5xx) or the network. Never her own sentence: « Clé
    interne invalide » is about the link between two services, not the subscriber's."""
    return pick(
        "Le service de facturation est momentanément indisponible. Réessayez dans "
        "quelques minutes.",
        "The billing service is unavailable right now. Try again in a few minutes.",
    )


async def _call(
    method: str,
    path: str,
    *,
    json: dict | None = None,
    params: dict | None = None,
    timeout: float = _READ_TIMEOUT,
    strict: bool = False,
) -> Any:
    target = _target()
    if target is None:
        if strict:
            raise AliceUnavailable(
                pick(
                    "Aucune console d'abonnement n'est configurée.",
                    "No subscription console is configured.",
                )
            )
        return None
    base, headers = target
    try:
        async with httpx.AsyncClient(timeout=timeout, verify=_tls()) as client:
            resp = await client.request(
                method, f"{base}{path}", headers=headers, json=json, params=params
            )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Alice %s %s injoignable : %s", method, path, exc)
        if strict:
            raise AliceUnavailable(billing_unavailable()) from None
        return None
    if resp.status_code == 404:
        return None
    if resp.status_code in (401, 403) or resp.status_code >= 500:
        # 🔴 NOT HER SENTENCE (the owner, 8 Nov 2026): see `billing_unavailable`.
        logger.warning("Alice %s %s -> %s", method, path, resp.status_code)
        if strict:
            raise AliceUnavailable(billing_unavailable())
        return None
    if resp.status_code >= 400:
        detail = None
        try:
            detail = resp.json().get("detail")
        except Exception:  # noqa: BLE001
            pass
        logger.warning("Alice %s %s -> %s %s", method, path, resp.status_code, detail)
        if strict:
            raise AliceRefused(
                detail
                if isinstance(detail, str) and detail.strip()
                else pick(
                    "Le service d'abonnement a refusé la demande.",
                    "The subscription service refused the request.",
                ),
                resp.status_code,
                resp.headers.get("X-Refusal"),
            )
        return None
    if not resp.content:
        return None
    return resp.json()


def console_configured() -> bool:
    """Whether a console drives this installation AT ALL - a question about CONFIGURATION.

    🔴 IT ANSWERS SOMETHING NO FAILED CALL EVER ANSWERS. « Nobody sells this fund a plan »
    and « the console did not reply » look identical to a caller that only sees `None`, and a
    quota that conflated the two would have gone unlimited for the whole of any outage. The
    guard asks this FIRST, and only then places a call it is allowed to fail on.
    """
    return _target() is not None


#: How long one process keeps a licence Alice answered. The licence is read on EVERY
#: request since 8 Nov 2026 (`licence_state.gate`): without a memory, each click of a fund
#: manager would wait on the console.
_LICENSE_TTL = 60.0
#: `{licence holder id: (monotonic time read, licence)}`. Only a licence Alice ANSWERED is
#: kept: a silence or a refusal is asked again at the next request.
_licence_cache: dict[UUID, tuple[float, dict]] = {}


def invalidate_license_cache(user_id: UUID | None = None) -> None:
    """Forget what this process remembers of a licence (all of them with no id).

    🔴 CALLED WHEN ALICE SAYS THE LICENCE CHANGED. Alice sends Invest no licence webhook:
    her `/internal/managers/{id}/block` and `/unblock` are the signal, and a plan changed
    through « Mon abonnement » passes here too. ⚠️ ONE PROCESS: another worker of the
    backend keeps its copy until `_LICENSE_TTL` runs out.
    """
    if user_id is None:
        _licence_cache.clear()
    else:
        _licence_cache.pop(user_id, None)


async def get_license(user_id: UUID, *, strict: bool = False) -> dict | None:
    """The licence filed under this id: plan, price, blocking, included features, ceiling,
    and Alice's billing calendar (`billing_starts_on`, `has_payment_method`,
    `payment_failed_on`, `suspension_on`, each optional: `services.licence_state`).

    🔴 ASK IT FOR THE FIRM'S ROOT (`firm_scope.firm_of`), never for a colleague's own id:
    Alice files ONE licence, the subscriber's, and has none for anybody else.

    ⚠️ `strict` IS FOR CALLERS THAT ENFORCE, not for callers that display. The subscription
    screen wants a soft `None` and shows « unknown »; the quota guard wants the failure,
    because the alternative is granting an allowance nobody checked.
    """
    kept = _licence_cache.get(user_id)
    if kept is not None and time.monotonic() - kept[0] < _LICENSE_TTL:
        return kept[1]
    licence = await _call("GET", f"/api/v1/internal/license/{user_id}", strict=strict)
    if isinstance(licence, dict):
        _licence_cache[user_id] = (time.monotonic(), licence)
    return licence


# ── The erasure of an ended subscription's space (the owner, 13 Nov 2026) ──────────────
# docs/THE_SPACE_IS_ERASED_AFTER_THE_EXPORT_DAYS.md. Alice decides the day, this product
# checks it: every answer below is read strictly, and anything but a clean 200 erases
# nothing.


async def _strict_get(path: str, *, params: dict | None = None) -> object | None:
    """The body of a 200 from Alice, never from a cache; None on anything else (no console,
    a 404, a refusal, an outage, a timeout, an unreadable body)."""
    target = _target()
    if target is None:
        return None
    base, headers = target
    try:
        async with httpx.AsyncClient(timeout=_ACTION_TIMEOUT, verify=_tls()) as client:
            resp = await client.get(f"{base}{path}", headers=headers, params=params)
        if resp.status_code != 200:
            logger.warning("Alice GET %s -> %s", path, resp.status_code)
            return None
        return resp.json()
    except Exception as exc:  # noqa: BLE001 - every failure is the same fact: unknown
        logger.warning("Alice GET %s failed: %s", path, exc)
        return None


async def fresh_licence(user_id: UUID | str) -> dict | None:
    """🔴 THE LICENCE AN ERASURE RESTS ON: asked of Alice NOW, never from the cache
    (`get_license` keeps an answer 60 s), and kept only on a 200 whose body is an object.
    A 404, an outage, a timeout or an unreadable body all answer None, and None erases
    nothing."""
    body = await _strict_get(f"/api/v1/internal/license/{user_id}")
    return body if isinstance(body, dict) else None


async def erasures_due(product: str | None = None) -> list[dict] | None:
    """The ended licences of this product whose space Alice schedules for erasure
    (`/internal/erasures`): `[{manager_user_id, access_until, erase_on, status}]`. None
    unless she answered a 200 with a list of objects: an unknown answer plans and
    withdraws nothing."""
    body = await _strict_get(
        "/api/v1/internal/erasures", params={"product": product or PRODUCT}
    )
    if not isinstance(body, list) or not all(isinstance(x, dict) for x in body):
        return None
    return body


async def say_erasure_hold(
    user_id: UUID | str, code: str | None, product: str | None = None
) -> bool:
    """Tells Alice that this product holds the erasure of the space, and why (`code`, one
    of `core.self_delete.HOLD_CODES`), or that its hold ended (`None`)
    (`/internal/license/{id}/erasure-hold`, the owner, 14 Nov 2026): her console then says
    « Retenu par le produit » instead of a day, and rings no bell. Said every morning the
    erasure is planned, so a failure is said again the next one. True on a 200; False
    otherwise, a 404 included (an Alice that does not know the route yet). Never raises,
    never erases or blocks anything."""
    target = _target()
    if target is None:
        return False
    base, headers = target
    try:
        async with httpx.AsyncClient(timeout=_ACTION_TIMEOUT, verify=_tls()) as client:
            resp = await client.post(
                f"{base}/api/v1/internal/license/{user_id}/erasure-hold",
                headers=headers,
                json={"product": product or PRODUCT, "code": code},
            )
    except Exception as exc:  # noqa: BLE001 - said again the next morning
        logger.warning("Alice erasure-hold failed for %s: %s", user_id, exc)
        return False
    if resp.status_code != 200:
        logger.warning("Alice erasure-hold %s -> %s", user_id, resp.status_code)
        return False
    return True


async def report_account_deleted(
    user_id: UUID | str,
    *,
    deleted_on: date,
    cause: str,
    counts: dict[str, int] | None = None,
    product: str | None = None,
) -> bool:
    """Tells Alice that the subscriber's space was purged here
    (`/internal/license/{id}/account-deleted`): she stops the billing, purges the licence
    and writes the day on the invoices she KEEPS. `cause` says why (« subscription_ended »
    once the export days ran out) and `counts` what was erased, in numbers only. Idempotent
    at Alice. True on a 200; False when refused or unreachable, and the caller tells her
    again at the next pass."""
    target = _target()
    if target is None:
        return False
    base, headers = target
    payload: dict = {
        "product": product or PRODUCT,
        "deleted_on": deleted_on.isoformat(),
        "cause": cause,
    }
    if counts:
        payload["counts"] = counts
    try:
        async with httpx.AsyncClient(timeout=_ACTION_TIMEOUT, verify=_tls()) as client:
            resp = await client.post(
                f"{base}/api/v1/internal/license/{user_id}/account-deleted",
                headers=headers,
                json=payload,
            )
    except Exception as exc:  # noqa: BLE001 - told again at the next pass
        logger.warning("Alice account-deleted failed for %s: %s", user_id, exc)
        return False
    if resp.status_code != 200:
        logger.warning("Alice account-deleted %s -> %s", user_id, resp.status_code)
        return False
    return True


async def payment_config() -> dict:
    """Payment methods this product may offer: card (Stripe) and/or transfer (bank details).

    ⚠️ THE SCOPE IS `invest`, NOT `immo`. Each product carries its own bank details and its
    own Stripe account in the console; reading a sister product's would print another
    company's IBAN on our screen.
    """
    data = await _call(
        "GET", "/api/v1/internal/payment-config", params={"app": "invest"}
    )
    return data or {"stripe_enabled": False, "rib_enabled": False}


async def comm_config() -> dict | None:
    """The effective e-mail configuration for THIS product, or None when Alice is silent.

    🔴 IT GOES THROUGH `_call`, AND THAT IS THE WHOLE POINT OF PUTTING IT HERE. The first
    version of the caller built its own request and presented `ALICE_INTERNAL_KEY` - the
    INBOUND key, the one Alice shows when calling this product. Alice answered 401, the
    caller fell back on the environment, and a manager who had just filled the console in
    correctly kept reading << sending is not configured >>. Nothing failed loudly.

    One house knows the console's address and which of the two keys opens it.
    """
    return await _call("GET", "/api/v1/internal/comm-config", params={"app": "invest"})


async def billing(
    method: str,
    action: str,
    user_id: UUID,
    *,
    json: dict | None = None,
    strict: bool = True,
) -> Any:
    """One of Alice's `/internal/billing/{action}/{user_id}` operations."""
    return await _call(
        method,
        f"/api/v1/internal/billing/{action}/{user_id}",
        json=json,
        timeout=_ACTION_TIMEOUT,
        strict=strict,
    )


async def lookup(path: str, params: dict[str, str], fallback: Any) -> Any:
    """One of Alice's common lookups (`countries`, `company`, `address`, `town`).

    🔴 THE REGISTERS ARE READ BY THE CONSOLE, NEVER HERE (the manager, 28 Sept 2026:
    everything common lives in Alice, reachable by API). This product only relays, with
    the same outbound key as every other call in this file.

    ⚠️ THE FALLBACK IS RETURNED FOR ANY ANSWER OF THE WRONG SHAPE, not only for silence: a
    list where a dict was expected, or a body that is not JSON, must degrade the form to
    typing by hand, never turn into a 500 on a sign-up screen.
    """
    try:
        data = await _call(
            "GET",
            f"/api/v1/internal/lookups/{path}",
            params=params,
            timeout=_LOOKUP_TIMEOUT,
        )
    except ValueError:
        return fallback
    return data if isinstance(data, type(fallback)) else fallback


#: 🔴 WRITTEN OUT IN FULL, NOT ASSEMBLED. These paths are a contract with ANOTHER
#: repository, the same one every sibling product calls; the product code travels as a
#: parameter the console REQUIRES (it used to default to Immo and published Immo's prices).
_PLANS_PATH = "/api/v1/internal/plans"
_LEADS_PATH = "/api/v1/internal/leads"
PRODUCT = "invest"


class SignupRefused(ValueError):
    """The console refused a sign-up and said why, in one sentence the person can act on.

    `status` is what the product answers: 400 for a field to correct, 409 when the terms
    the page showed changed while it was being filled (the page is to be reloaded).
    """

    def __init__(self, sentence: str, status: int = 400) -> None:
        super().__init__(sentence)
        self.status = status


class SignupNotAnswered(RuntimeError):
    """The sign-up LEFT, and the console did not answer in time: it may well be filed.

    ⚠️ NOT A REFUSAL AND NOT A LOSS. The console may have filed it and sent the
    confirmation e-mail; « not recorded » would then be a lie, and the prospect who tries
    again is told the account already exists.
    """


async def public_plans() -> list[dict]:
    """The plans the console sells for THIS product, as its catalogue lists them.

    ⚠️ FAIL-SOFT: an empty list when the console is silent, unconfigured or answers
    something that is not a list. The pricing page then says so and still offers the form.
    """
    try:
        data = await _call("GET", _PLANS_PATH, params={"product": PRODUCT})
    except ValueError:
        return []
    return data if isinstance(data, list) else []


def _lead_unavailable() -> str:
    return pick(
        "Nous n'avons pas pu enregistrer votre demande. Réessayez dans un instant"
        + OR_WRITE,
        "We could not record your request. Try again in a moment" + OR_WRITE,
    )


async def file_lead(payload: dict) -> dict:
    """Hand a sign-up to the console and return what it answered.

    🔴 NEVER FAIL-SOFT, and that is the one difference with every read above: a request
    swallowed in silence sends the prospect waiting for an answer that will never come.
    Raises `SignupRefused` with the console's sentence on a 422 (« Indiquez votre prénom
    et votre nom. »), `SignupNotAnswered` when the request left but no answer came in
    time, `AliceUnavailable` on any other failure.
    """
    target = _target()
    if target is None:
        raise AliceUnavailable(_lead_unavailable())
    base, headers = target
    try:
        async with httpx.AsyncClient(timeout=_SIGNUP_TIMEOUT, verify=_tls()) as client:
            resp = await client.post(
                f"{base}{_LEADS_PATH}", headers=headers, json=payload
            )
    except (httpx.ReadTimeout, httpx.WriteTimeout):
        # The request reached the console (or was being written to it): only its answer
        # is missing. A connection refused or a connect timeout never left, and stays below.
        logger.warning("Alice POST %s: sent, no answer in time", _LEADS_PATH)
        raise SignupNotAnswered() from None
    except Exception as exc:  # noqa: BLE001
        logger.warning("Alice POST %s injoignable : %s", _LEADS_PATH, exc)
        raise AliceUnavailable(_lead_unavailable()) from None
    if resp.status_code >= 400:
        detail = None
        try:
            detail = resp.json().get("detail")
        except Exception:  # noqa: BLE001
            pass
        if resp.status_code == 422 and isinstance(detail, str) and detail.strip():
            raise SignupRefused(detail.strip())
        if resp.status_code == 409 and isinstance(detail, str) and detail.strip():
            raise SignupRefused(detail.strip(), status=409)
        logger.warning("Alice POST %s -> %s", _LEADS_PATH, resp.status_code)
        raise AliceUnavailable(_lead_unavailable())
    try:
        said = resp.json() if resp.content else {}
    except ValueError:
        said = {}
    return said if isinstance(said, dict) else {}


_EMAIL_THEMES_PATH = "/api/v1/internal/email-themes"


async def email_themes(etag: str | None) -> tuple[int, Any, str | None] | None:
    """The console's catalogue of e-mail looks: `(status, body, etag)`, or None when silent.

    ⚠️ ITS OWN REQUEST RATHER THAN `_call`, because the answer's HEADERS matter: the console
    tags its catalogue, and a copy revalidated with `If-None-Match` comes back as a bare 304
    while nothing changed. `_call` would read that empty answer as « nothing to say ».

    `(304, None, etag)` means « keep your copy »; `(200, body, etag)` carries a new one; None
    covers an unconfigured console, an unreachable one and any refusal, and the caller keeps
    whatever copy it has. The key is the OUTBOUND one, as for every call in this file.
    """
    target = _target()
    if target is None:
        return None
    base, headers = target
    if etag:
        headers = {**headers, "If-None-Match": etag}
    try:
        async with httpx.AsyncClient(timeout=_READ_TIMEOUT, verify=_tls()) as client:
            resp = await client.get(
                f"{base}{_EMAIL_THEMES_PATH}", headers=headers, params={"app": PRODUCT}
            )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Alice GET %s unreachable: %s", _EMAIL_THEMES_PATH, exc)
        return None
    if resp.status_code == 304:
        return 304, None, resp.headers.get("etag") or etag
    if resp.status_code != 200:
        logger.warning("Alice GET %s -> %s", _EMAIL_THEMES_PATH, resp.status_code)
        return None
    try:
        body = resp.json()
    except ValueError:
        return None
    return 200, body, resp.headers.get("etag")


async def invoices(user_id: UUID) -> list[dict]:
    data = await _call("GET", f"/api/v1/internal/invoices/{user_id}")
    return data if isinstance(data, list) else []


async def invoice_pdf(user_id: UUID, invoice_id: str) -> tuple[bytes, str] | None:
    """The PDF bytes of one subscription invoice, and the filename Alice named it."""
    target = _target()
    if target is None:
        return None
    base, headers = target
    try:
        async with httpx.AsyncClient(timeout=_ACTION_TIMEOUT, verify=_tls()) as client:
            resp = await client.get(
                f"{base}/api/v1/internal/invoices/{user_id}/{invoice_id}/pdf",
                headers=headers,
            )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Alice invoice pdf injoignable : %s", exc)
        return None
    if resp.status_code != 200:
        return None
    return resp.content, resp.headers.get(
        "content-disposition", 'attachment; filename="FACTURE.pdf"'
    )


async def credit_note_pdf(user_id: UUID, note_id: UUID) -> tuple[bytes, str] | None:
    """The PDF bytes of one credit note on a subscription invoice, and its filename.

    🔴 THE OWNER, 6 NOV 2026: the credit notes shown in « Mon abonnement ».
    Alice answers 404 unless the note corrects a subscription invoice of THIS manager.
    """
    target = _target()
    if target is None:
        return None
    base, headers = target
    try:
        async with httpx.AsyncClient(timeout=_ACTION_TIMEOUT, verify=_tls()) as client:
            resp = await client.get(
                f"{base}/api/v1/internal/invoices/{user_id}/credit-notes/{note_id}/pdf",
                headers=headers,
            )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Alice credit note pdf unreachable: %s", exc)
        return None
    if resp.status_code != 200:
        return None
    return resp.content, resp.headers.get(
        "content-disposition", 'attachment; filename="AVOIR.pdf"'
    )


# ── Terms of use, terms of sale and data processing agreement ─────────────────────────
#
# 🔴 ALICE HOLDS THE TEXTS AND THE PROOF; THIS PRODUCT KEEPS NOTHING (the manager, 2 Oct
# 2026): no table, no column, no copy of a text. These calls relay, with the OUTBOUND key,
# so that key never reaches a browser.
#
# ⚠️ EVERY ONE OF THEM IS FAIL-SOFT, and None always means « Alice did not answer ». What
# a caller makes of that differs, and is decided where the caller stands: an existing
# account goes on working (`api/v1/terms.py`), a new sign-up is refused (`api/v1/public.py`).

_TERMS_PATH = "/api/v1/terms"


class TermsReply:
    """Alice's status code and body, for the calls where a refusal carries meaning.

    ⚠️ A 404 IS NOT A FAILURE HERE: « nothing published » means no box and nothing owed,
    and a 409 carries the sentence the page must show. Collapsing them into None, as `_call`
    does, would make « no terms » and « Alice is down » the same answer.
    """

    __slots__ = ("status", "body")

    def __init__(self, status: int, body: Any) -> None:
        self.status = status
        self.body = body

    @property
    def detail(self) -> str | None:
        """Alice's own sentence for a refusal, when she gave one."""
        found = self.body.get("detail") if isinstance(self.body, dict) else None
        return found.strip() if isinstance(found, str) and found.strip() else None


async def _terms_request(
    method: str, path: str, *, params: dict | None = None, json: dict | None = None
) -> TermsReply | None:
    target = _target()
    if target is None:
        return None
    base, headers = target
    try:
        async with httpx.AsyncClient(timeout=_READ_TIMEOUT, verify=_tls()) as client:
            resp = await client.request(
                method,
                f"{base}{_TERMS_PATH}{path}",
                headers=headers,
                params=params,
                json=json,
            )
    except Exception as exc:  # noqa: BLE001
        logger.warning("Alice %s %s unreachable: %s", method, path, exc)
        return None
    try:
        body = resp.json() if resp.content else None
    except ValueError:
        body = None
    if resp.status_code >= 500:
        logger.warning("Alice %s %s -> %s", method, path, resp.status_code)
        return None
    return TermsReply(resp.status_code, body)


async def terms_text(
    kind: str,
    *,
    language: str,
    audience: str,
    product: str = PRODUCT,
    version: str | None = None,
    newcomer: bool = False,
) -> TermsReply | None:
    """One text: the one in force, the one a newcomer is asked, or a named version."""
    params: dict[str, str] = {
        "kind": kind,
        "product": product,
        "audience": audience,
        "language": language,
    }
    if version:
        params["version"] = version
    if newcomer:
        params["newcomer"] = "true"
    return await _terms_request("GET", "/current", params=params)


async def terms_status(
    account_id: UUID, *, audience: str, subscriber: bool
) -> dict | None:
    """What this account still owes: `{cgu, cgv, dpa}`, or None when Alice did not answer.

    ⚠️ `dpa` IS ABSENT from an Alice deployed before 13 Oct 2026: read as nothing owed."""
    reply = await _terms_request(
        "GET",
        f"/accounts/{PRODUCT}/{account_id}/status",
        params={"audience": audience, "subscriber": "true" if subscriber else "false"},
    )
    if reply is None or reply.status != 200 or not isinstance(reply.body, dict):
        return None
    return reply.body


async def accept_terms(payload: dict) -> TermsReply | None:
    """Record one acceptance; Alice checks the version against the one owed."""
    return await _terms_request("POST", "/accept", json=payload)


async def subprocessors(product: str = PRODUCT) -> TermsReply | None:
    """The sub-processors the data processing agreement authorises, today and announced.

    Public at Alice's (a client reads the list BEFORE accepting): `{current, announced,
    contact_email}`. None when she did not answer.
    """
    return await _terms_request("GET", "/subprocessors", params={"product": product})


async def terms_history(account_id: UUID) -> list | None:
    """What this account accepted, most recent first; None when Alice did not answer."""
    reply = await _terms_request("GET", f"/accounts/{PRODUCT}/{account_id}/history")
    if reply is None or reply.status != 200 or not isinstance(reply.body, list):
        return None
    return reply.body


#: A page seen is not worth waiting for: Alice answers in a few milliseconds or not at all.
_AUDIENCE_TIMEOUT = 3.0


async def record_audience_hit(hit: dict) -> bool:
    """Relays one public page seen to Alice (`POST /internal/audience/hits`), after the
    visitor's answer is gone (`api/v1/audience.py`). Fail-soft: a lost visit is a lost
    visit, never an error.

    The visitor's address and user agent travel to Alice, on our own servers, so that she
    tells robots apart and counts a visitor once a day; she writes neither."""
    answer = await _call(
        "POST", "/api/v1/internal/audience/hits", json=hit, timeout=_AUDIENCE_TIMEOUT
    )
    return answer is not None
