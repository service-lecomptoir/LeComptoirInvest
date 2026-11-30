"""The one door to a mail relay: a SHARED CORE, the same file byte for byte in every product.

🔴 THE RISK (the owner's carte blanche, security, 29 Nov 2026). Each product sends its
letters through the relay Alice serves it (`/internal/comm-config`: `smtp_host`,
`smtp_port`) and connects there FROM ITS OWN SERVER, with the relay's login and password.
A host typed on Alice's console was connected to as written: `127.0.0.1`,
`169.254.169.254` (cloud metadata), a Docker service name, a name resolving to `10.0.0.8`,
port 22 or 5432. Alice now refuses such a relay when it is saved and no longer serves one
(`smtp_refused`); this door is the same rule where the connection is made, against a DNS
answer changed since Alice checked it (DNS rebinding).

THE RULE, for any relay but the environment's (`check`), the one of Alice's
`outbound_url.check_relay`:
  * a public NAME, never an IP literal, a single label or a local-only suffix;
  * port 587 or 2525 (STARTTLS). Never 465: no relay of the house uses it and no product
    speaks implicit TLS. Never 25, nor the port of an inner service (22, 5432, 6379...);
  * every address the name resolves to is public, resolved AT THE CALL; the connection
    goes to the address just checked, while the NAME stays the one TLS checks the
    certificate against (SNI, STARTTLS).

⚠️ THE RELAY OF THE PRODUCT'S OWN ENVIRONMENT IS NOT GUARDED, and says so
(`is_environment_relay`): `SMTP_HOST`/`SMTP_PORT` (`EMAIL_HOST`/`EMAIL_PORT` in some
products) come from the shared store `~/shared/smtp.env` (Brevo's relay in production) or
from the recette's compose (`mailpit`, port 1025, an inner name on purpose). Every caller
names its environment's relay at every call (`environment=`).

🔴 NO MODULE OF A PRODUCT IMPORTS `smtplib` OR `aiosmtplib` BUT THIS ONE. A test of each
product says so and pins this file's SHA-256; Portail360's batch « Noyaux communs à jour »
compares every copy with Immo's. Change it in Immo, copy it everywhere, pin it again.
`aiosmtplib` is imported when called: three products send with `smtplib` and do not carry it.

No test reaches the DNS nor a relay: `RESOLVE` and `OPEN` are replaced.
"""

from __future__ import annotations

import asyncio
import ipaddress
import re
import smtplib
import socket
from collections.abc import Callable
from dataclasses import dataclass
from email.message import EmailMessage
from typing import Any

#: The ports a relay may name: submission with STARTTLS (587) and its usual alternative.
RELAY_PORTS: frozenset[int] = frozenset({587, 2525})

#: Names that only mean something inside a network (RFC 6761, 6762, 8375 and common use).
LOCAL_SUFFIXES: tuple[str, ...] = (
    ".localhost",
    ".local",
    ".localdomain",
    ".internal",
    ".intranet",
    ".lan",
    ".home",
    ".corp",
    ".home.arpa",
    ".in-addr.arpa",
    ".ip6.arpa",
)

#: Why a relay is refused: a short word, never the DNS answer.
PORT = "port"
IP_LITERAL = "ip_literal"
LOCAL_NAME = "local_name"
NOT_A_HOST = "not_a_host"
NOT_PUBLIC = "not_public"
UNRESOLVED = "unresolved"

#: What a relay host may be written with once IDNA-encoded: letters, digits, dots,
#: hyphens (and the underscore some providers use). No scheme, path, user, port, blank.
_HOST_CHARACTERS = re.compile(r"[a-z0-9._-]+")


#: smtplib's own error, for a sender that catches it without importing smtplib.
SMTPException = smtplib.SMTPException


class RelayRefused(OSError):
    """The relay may not be connected to; `reason` is one of the words above.

    An `OSError`, as a refused connection is: every sender that already catches a failed
    connection catches this one, and a fallback that only fires « when the letter certainly
    did not leave » fires on it (nothing was handed over)."""

    def __init__(self, reason: str, host: object = "", port: object = "") -> None:
        super().__init__(f"SMTP relay {host}:{port} refused by the outbound guard ({reason})")
        self.reason = reason


@dataclass(frozen=True)
class Target:
    host: str
    port: int
    addresses: tuple[str, ...]


def _embedded_v4(ip: ipaddress.IPv6Address) -> list[ipaddress.IPv4Address]:
    found: list[ipaddress.IPv4Address] = []
    if ip.ipv4_mapped is not None:
        found.append(ip.ipv4_mapped)
    if ip.sixtofour is not None:
        found.append(ip.sixtofour)
    if ip.teredo is not None:
        found.extend(ip.teredo)
    if ip in ipaddress.IPv6Network("64:ff9b::/96"):  # NAT64, RFC 6052
        found.append(ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF))
    return found


def is_public(address: str) -> bool:
    """True only for an address on the public Internet."""
    try:
        ip = ipaddress.ip_address(address.split("%", 1)[0])
    except ValueError:
        return False
    if (
        not ip.is_global
        or ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    ):
        return False
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.is_site_local:
            return False
        return all(is_public(str(v4)) for v4 in _embedded_v4(ip))
    return True


def _is_ip(text: str) -> bool:
    try:
        ipaddress.ip_address(text)
    except ValueError:
        return False
    return True


def relay_name(host: object) -> str:
    """The relay's NAME (IDNA, lower case, no trailing dot), or a refusal: never an IP
    literal, a single label, a name under a local-only suffix, nor anything but a host."""
    raw = str(host or "").strip()
    if raw.startswith("[") and raw.endswith("]"):  # `[::1]`, an IPv6 literal
        raise RelayRefused(IP_LITERAL, raw)
    try:
        name = raw.encode("idna").decode("ascii").lower().rstrip(".")
    except UnicodeError:
        raise RelayRefused(NOT_A_HOST, raw) from None
    if _is_ip(name):
        raise RelayRefused(IP_LITERAL, name)
    if not name or not _HOST_CHARACTERS.fullmatch(name):
        raise RelayRefused(NOT_A_HOST, raw)
    if "." not in name or name == "localhost" or name.endswith(LOCAL_SUFFIXES):
        raise RelayRefused(LOCAL_NAME, name)
    if name.replace(".", "").isdigit():  # `2130706433`, `127.1`: an IP in disguise
        raise RelayRefused(IP_LITERAL, name)
    return name


def relay_port(port: object, host: object = "") -> int:
    """The relay's port when it is one of `RELAY_PORTS`, or a refusal."""
    try:
        number = int(str(port).strip())
    except (TypeError, ValueError):
        raise RelayRefused(PORT, host, port) from None
    if number not in RELAY_PORTS:
        raise RelayRefused(PORT, host, port)
    return number


def _system_resolve(host: str, port: int) -> list[str]:
    infos = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM, proto=socket.IPPROTO_TCP)
    return [str(info[4][0]) for info in infos]


def _system_open(address: str, port: int, timeout: float | None) -> socket.socket:
    return socket.create_connection((address, port), timeout=timeout)


#: The resolver and the connection; the tests replace them (no test reaches the network).
RESOLVE: Callable[[str, int], list[str]] = _system_resolve
OPEN: Callable[[str, int, float | None], socket.socket] = _system_open


def check(host: object, port: object) -> Target:
    """The relay may be connected to: its name, its port, and every address it resolves to
    NOW, all public. Raises `RelayRefused` otherwise (`UNRESOLVED` when the DNS is silent)."""
    number = relay_port(port, host)
    name = relay_name(host)
    try:
        addresses = RESOLVE(name, number)
    except (OSError, UnicodeError):
        raise RelayRefused(UNRESOLVED, name, number) from None
    if not addresses:
        raise RelayRefused(UNRESOLVED, name, number)
    if not all(is_public(a) for a in addresses):
        raise RelayRefused(NOT_PUBLIC, name, number)
    return Target(host=name, port=number, addresses=tuple(dict.fromkeys(addresses)))


def _same_host(a: object, b: object) -> bool:
    return str(a or "").strip().lower().rstrip(".") == str(b or "").strip().lower().rstrip(".")


def _port_or_587(port: object) -> int:
    try:
        return int(str(port or 587).strip())
    except ValueError:
        return -1


def is_environment_relay(host: object, port: object, environment: tuple[Any, Any] | None) -> bool:
    """True when `host`:`port` is the relay of the product's own environment (`environment`,
    its host and port as the settings hold them): not typed on a console, not guarded."""
    if not environment or not str(environment[0] or "").strip():
        return False
    return _same_host(host, environment[0]) and _port_or_587(port) == _port_or_587(environment[1])


def open_checked(host: object, port: object, timeout: float | None) -> tuple[str, socket.socket]:
    """Checks the relay now, then connects to each checked address in turn (an AAAA first on
    a host without an IPv6 route must not make the relay unreachable). Returns the NAME,
    for TLS, and the connected socket."""
    target = check(host, port)
    last: OSError | None = None
    for address in target.addresses:
        try:
            return target.host, OPEN(address, target.port, timeout)
        except OSError as exc:  # TimeoutError included
            last = exc
    raise last or OSError("unreachable")


async def send(
    message: EmailMessage,
    *,
    host: str,
    port: int,
    environment: tuple[Any, Any] | None,
    tls_context: Any,
    **options: Any,
) -> Any:
    """`aiosmtplib.send(message, ...)` through the door: by its name for the environment's
    relay, at the address just checked for any other. `tls_context` is named at every call:
    the product's trust store, read once (given none, aiosmtplib reads the system's again in
    the event loop at each letter). `options` are aiosmtplib's own (`username`, `password`,
    `start_tls`, `recipients`, `timeout`...)."""
    import aiosmtplib

    if is_environment_relay(host, port, environment):
        return await aiosmtplib.send(
            message, hostname=host, port=port, tls_context=tls_context, **options
        )
    name, sock = await asyncio.to_thread(open_checked, host, port, options.get("timeout") or 60)
    try:
        return await aiosmtplib.send(
            message, hostname=name, sock=sock, tls_context=tls_context, **options
        )
    finally:
        sock.close()  # already closed when aiosmtplib closed its own


class _CheckedSMTP(smtplib.SMTP):
    """`smtplib.SMTP` connected to the address just checked; `_host`, the name STARTTLS
    checks the certificate against, stays the relay's name."""

    def _get_socket(self, host: Any, port: Any, timeout: Any) -> socket.socket:
        seconds = timeout if isinstance(timeout, (int, float)) else None
        return open_checked(host, port, seconds)[1]


def open_smtp(
    host: str, port: int, *, timeout: float, environment: tuple[Any, Any] | None
) -> smtplib.SMTP:
    """A connected `smtplib.SMTP` (a context manager, as before): by its name for the
    environment's relay, at the address just checked for any other."""
    if is_environment_relay(host, port, environment):
        return smtplib.SMTP(host, port, timeout=timeout)
    return _CheckedSMTP(host, port, timeout=timeout)


def may_have_left(exc: BaseException) -> bool:
    """True when the relay went silent once the message may have been handed over (a
    timeout, a dropped connection): resending it elsewhere could deliver it twice. A refusal
    of this door, a refused login or an explicit answer of the relay is certain: not sent."""
    silent: tuple[type[BaseException], ...] = (
        TimeoutError,
        ConnectionResetError,
        smtplib.SMTPServerDisconnected,
    )
    try:
        import aiosmtplib
    except ImportError:  # a product that sends with smtplib only
        return isinstance(exc, silent)
    return isinstance(
        exc, (*silent, aiosmtplib.SMTPTimeoutError, aiosmtplib.SMTPServerDisconnected)
    )


__all__ = [
    "IP_LITERAL",
    "LOCAL_NAME",
    "NOT_A_HOST",
    "NOT_PUBLIC",
    "OPEN",
    "PORT",
    "RELAY_PORTS",
    "RESOLVE",
    "SMTPException",
    "UNRESOLVED",
    "RelayRefused",
    "Target",
    "check",
    "is_environment_relay",
    "is_public",
    "may_have_left",
    "open_checked",
    "open_smtp",
    "relay_name",
    "relay_port",
    "send",
]
