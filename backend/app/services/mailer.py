"""Sending an e-mail, and refusing loudly when it cannot be sent.

⚠️ IN `services/` AND NOT `core/`, because it reads the configuration Alice holds. `core/`
is the pure half of this product - rules that can be argued about with a pencil - and a
module that makes a network call to a console does not belong there. The sibling product
puts its own mailer in exactly the same place.

🔴 A FAILED SEND MUST NEVER LOOK LIKE A SENT ONE. This product records `notified_on` on a
capital call, and `LateCall.never_notified` exists so a fund can tell « this investor is
late » from « we never wrote to them ». A mailer that swallowed a failure and let the caller
mark the notice as sent would destroy exactly that distinction: the column would say the
letter went out, the investor would have received nothing, and the fund would chase them for
it. So this module RAISES, and the caller marks nothing.

That is deliberately the opposite of the sister product's choice. Le Comptoir Immo's
`send_email` returns False and carries on, because a receipt that failed to send is an
annoyance. Here the send is the fact being recorded, and a silent failure is a false record.

🔴 THE CONFIGURATION COMES FROM ALICE, THE ENVIRONMENT IS ONLY A FALLBACK. That is the
platform's rule and the three sibling products already follow it. Reading `Settings` here
would have made this product the one place where a manager's change in the console does
nothing - and nothing would have failed, which is the shape of defect that costs most.

🔴 NO IDENTITY BORROWED FROM ANOTHER PRODUCT. The SMTP CONNECTION is shared across the
platform - one relay, one credential, rotated in one place. The SENDING IDENTITY never is.
`SMTP_FROM_EMAIL` has no default anywhere: an installation that never set it cannot send,
which is the right failure. A fallback on a sibling's address would put a property-management
tool's domain on a fund's capital call, and the investor would be right to treat it as a
phishing attempt.

⚠️ THE RELAY FILTERS BY IP. Brevo refuses with « 525 Unauthorized IP » until the sending
host's address is on its allow-list, and the message says nothing about IPs. When a send
fails from a new host, check that first.
"""

from __future__ import annotations

import logging
from email.message import EmailMessage

from app.core.i18n import pick
from app.core import mail_relay
from app.services.comm_config import get_effective_comm

logger = logging.getLogger(__name__)


class MailNotSent(Exception):
    """The letter did not go out, and the caller must not record that it did."""


async def is_configured() -> bool:
    """Can this installation send at all?

    Both halves are required: a host with no sender address cannot address a message, and a
    sender address with no host has nowhere to hand it to. Reported as one answer so a
    screen can say « sending is not set up » instead of failing at the click.
    """
    return (await get_effective_comm()).can_send


async def send(*, to: str, subject: str, body: str, html: str) -> None:
    """Hand one message to the relay, in plain text AND in its look, or raise saying why not.

    🔴 THE PLAIN TEXT COMES FIRST AND STAYS COMPLETE. A capital call notice is a legal
    demand whose whole content is a figure, a date and a reference the investor retypes; a
    client that strips HTML shows `body`, which carries all three. The HTML part is the same
    letter in the look Alice's catalogue gives it (`core.email_envelope`), never a letter
    with less in it.

    ⚠️ `html` IS REQUIRED, so no caller can send a naked mail by forgetting it: the look of
    last resort exists precisely so there is always one to pass.
    """
    settings = await get_effective_comm()
    if not settings.can_send:
        raise MailNotSent(
            pick(
                "L'envoi d'e-mail n'est pas configuré sur cette installation : le serveur "
                "SMTP ou l'adresse d'expédition manque. L'avis n'a pas été envoyé, et il "
                "n'est pas enregistré comme envoyé.",
                "E-mail sending is not configured on this installation: the SMTP server or "
                "the sender address is missing. The notice was not sent, and it is not "
                "recorded as sent.",
            )
        )
    if not (to or "").strip():
        raise MailNotSent(
            pick(
                "Ce destinataire n'a pas d'adresse e-mail enregistrée : l'avis ne peut pas "
                "lui être envoyé.",
                "This recipient has no e-mail address on record: the notice cannot be sent "
                "to them.",
            )
        )

    message = EmailMessage()
    message["From"] = f"{settings.SMTP_FROM_NAME} <{settings.SMTP_FROM_EMAIL}>"
    message["To"] = to
    message["Subject"] = subject
    message.set_content(body)
    message.add_alternative(html, subtype="html")

    try:
        # 🔴 THROUGH THE ONE DOOR (29 Nov 2026): the relay Alice serves is resolved now
        # and reached at an address checked public, on port 587 or 2525; this
        # installation's own relay (`ENVIRONMENT_RELAY`) is not guarded.
        await mail_relay.send(
            message,
            host=settings.SMTP_HOST,
            port=settings.SMTP_PORT,
            environment=settings.ENVIRONMENT_RELAY,
            username=settings.SMTP_USER or None,
            password=settings.SMTP_PASSWORD or None,
            # aiosmtplib's default context, as before this door.
            tls_context=None,
            start_tls=settings.SMTP_TLS,
        )
    except Exception as exc:  # noqa: BLE001 - every failure is the same fact: not sent
        logger.error("SMTP refused the notice to %s: %s", to, exc)
        raise MailNotSent(
            pick(
                f"Le serveur d'envoi a refusé le message : {exc}. L'avis n'a pas été "
                f"envoyé, et il n'est pas enregistré comme envoyé.",
                f"The sending server refused the message: {exc}. The notice was not sent, "
                f"and it is not recorded as sent.",
            )
        ) from exc


__all__ = ["MailNotSent", "is_configured", "send"]
