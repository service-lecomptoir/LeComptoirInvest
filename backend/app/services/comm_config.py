"""Where this product takes its sending configuration from: Alice first, the environment second.

🔴 THE CONFIGURATION COMES FROM ALICE, THE ENVIRONMENT IS ONLY A FALLBACK. That is the
platform's rule, and the sibling products already apply it with this same module. Writing
this product a `.env.prod` by hand instead would bring back exactly the gesture the shared
store and the console removed, which is editing one file per product every time anything
changes.

🔴 A SHARED CORE (30 Nov 2026): the same file, byte for byte, in BTP, Compta, Invest, PDF and
Syndic, BTP's being the reference. It was five copies that differed by one line (the
product's code, which only named the product in a log line) and by a paragraph: a fix in
one stayed in one. Each product's test pins its SHA-256, and Portail360's batch « Noyaux
communs à jour » compares every copy with BTP's. Change it in BTP, copy it everywhere, pin
it again. What belongs to the product stays out of it: the scope it asks Alice for
(`alice_client.comm_config`, `?app=`), its settings.

Alice's NON-EMPTY values are laid over the environment, never the other way round. With
Alice unreachable, sending carries on with whatever the environment holds: an unavailable
console must not stop a workspace writing to its recipients.

🔴 AND AN EMPTY VALUE REPLACES NOTHING, which is the finest point of the merge. Alice no
longer returns a shared sending address: a scope that entered none gets « ». If that empty
string overwrote the local value, filling the console in halfway would cut off sending for a
product that worked - an outage caused by configuring. It is ignored, and an absence on BOTH
sides makes the send refuse and say so.

⚠️ THE SENDING IDENTITY BELONGS TO THIS PRODUCT, never inherited. The connection is shared
(one relay, one credential, one rotation); the identity is not. A scope writing from another
product's domain sends a message the recipient is right to treat as a phishing attempt.
"""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass


from app.config import get_settings

logger = logging.getLogger(__name__)

#: Five minutes. Short enough that a change in the console shows up straight away, long
#: enough that a batch of notices does not make one request per letter.
_TTL_SECONDS = 300.0
_cache: dict = {"data": None, "ts": 0.0}


@dataclass(frozen=True)
class EffectiveComm:
    """What sending actually happens with.

    The field names are `Settings`' own, deliberately: the mailer reads one or the other
    without having to know which.
    """

    SMTP_HOST: str
    SMTP_PORT: int
    SMTP_USER: str
    SMTP_PASSWORD: str
    SMTP_FROM_EMAIL: str
    SMTP_FROM_NAME: str
    SMTP_TLS: bool
    #: This installation's OWN relay, host and port as its environment names them (the
    #: shared store's Brevo in production): the one relay the door of
    #: `app/core/mail_relay.py` leaves unguarded. Never laid over by Alice.
    ENVIRONMENT_RELAY: tuple[str, int] = ("", 587)

    @property
    def can_send(self) -> bool:
        """Both halves are required, and that is a decision.

        A server with no sending address does not know who the message is from; an address
        with no server has nobody to hand it to. Answered as one value so a screen can say
        « sending is not set up » before the click rather than after it.
        """
        return bool(self.SMTP_HOST and self.SMTP_FROM_EMAIL)


def _from_env() -> dict:
    settings = get_settings()
    return {
        "SMTP_HOST": settings.SMTP_HOST or "",
        "SMTP_PORT": int(settings.SMTP_PORT or 587),
        "SMTP_USER": settings.SMTP_USER or "",
        "SMTP_PASSWORD": settings.SMTP_PASSWORD or "",
        "SMTP_FROM_EMAIL": settings.SMTP_FROM_EMAIL or "",
        "SMTP_FROM_NAME": settings.SMTP_FROM_NAME or "",
        "SMTP_TLS": bool(getattr(settings, "SMTP_TLS", True)),
        "ENVIRONMENT_RELAY": (settings.SMTP_HOST or "", int(settings.SMTP_PORT or 587)),
    }


async def _fetch_alice() -> dict | None:
    """What Alice says about THIS product, or None when she does not answer.

    🔴 THE CALL GOES THROUGH `alice_client`, WHICH OWNS THE KEY. Two keys exist and they
    run in opposite directions: `ALICE_INTERNAL_KEY` is what Alice presents when calling this
    product, `ALICE_API_KEY` what this product presents when calling Alice. Building the
    request here meant choosing between them, and the first version chose wrong - Alice
    answered 401, this module fell back on the environment, and a manager who had just filled
    the console in correctly kept being told sending was not configured.

    ⚠️ AND THE FAILURE WAS SILENT, which is what made it worth moving rather than fixing in
    place. A 401 here looks exactly like << Alice is unreachable >>, and falling back on the
    environment is the right answer to that one.
    """
    from app.services import alice_client

    try:
        return await alice_client.comm_config()
    except Exception as exc:  # noqa: BLE001 - unreachable console: keep the environment
        logger.debug("Alice comm-config unavailable: %s", exc)
        return None


_FROM_ALICE = {
    "smtp_host": "SMTP_HOST",
    "smtp_user": "SMTP_USER",
    "smtp_password": "SMTP_PASSWORD",
    "smtp_from_email": "SMTP_FROM_EMAIL",
    "smtp_from_name": "SMTP_FROM_NAME",
}


def _merge(env: dict, alice: dict | None) -> dict:
    merged = dict(env)
    if not alice:
        return merged
    for theirs, ours in _FROM_ALICE.items():
        value = alice.get(theirs)
        if value:  # 🔴 empty overwrites nothing: see the module header
            merged[ours] = value
    if alice.get("smtp_port"):
        merged["SMTP_PORT"] = int(alice["smtp_port"])
    if "smtp_tls" in alice:
        merged["SMTP_TLS"] = bool(alice["smtp_tls"])
    # 🔴 A RELAY ALICE REFUSES TO SERVE IS NO RELAY, never the environment's (29 Nov 2026).
    # Alice serves no typed relay that fails the outbound guard: `smtp_host` comes empty
    # and `smtp_refused` says why. Merged as « empty overwrites nothing », the
    # environment's relay would have taken its place in silence. No e-mail leaves until
    # the relay is corrected in Alice, and the log says so.
    why = (alice.get("smtp_refused") or "").strip()
    if why:
        merged["SMTP_HOST"] = ""
        logger.error(
            "comm-config: Alice serves no SMTP relay for this product (%s); no e-mail "
            "leaves until it is corrected in Alice, the environment's relay is not used "
            "instead.",
            why,
        )
    return merged


async def _read() -> EffectiveComm:
    now = time.monotonic()
    if _cache["data"] is None or (now - _cache["ts"]) > _TTL_SECONDS:
        _cache["data"] = _merge(_from_env(), await _fetch_alice())
        _cache["ts"] = now
    return EffectiveComm(**_cache["data"])


async def get_effective_comm() -> EffectiveComm:
    """The configuration in force, five minutes old at most - unless it says « no ».

    🔴 A REFUSAL IS NEVER SERVED FROM THE CACHE. What a manager does after « sending is not
    configured » is go and configure it, then come straight back and try again. With a flat
    five-minute cache they would meet the same refusal, on a product that is now correctly
    set up - a refusal that outlives its own cause, which is the most maddening kind.

    ⚠️ THE COST IS BOUNDED BECAUSE IT ONLY HAPPENS ON THE NEGATIVE PATH. A configured
    installation never re-reads: the cache exists so a batch of notices does not make one
    request per letter, and a batch only runs when sending works.
    """
    effective = await _read()
    if effective.can_send:
        return effective
    forget()
    return await _read()


def forget() -> None:
    """Drop the cached answer so the next read goes back to Alice."""
    _cache["data"] = None
    _cache["ts"] = 0.0


__all__ = ["EffectiveComm", "forget", "get_effective_comm"]
