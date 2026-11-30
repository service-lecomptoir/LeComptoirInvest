"""Every SMTP connection of this product goes through the one door, the shared core
`app/core/mail_relay.py` (the owner's carte blanche, security, 29 Nov 2026).

🔴 THE RISK. The product connects, from its own server and with the relay's login, to the
relay Alice serves it. A host typed on Alice's console was connected to as written: an
inner address, a Docker service name, a name resolving inside, port 22 or 5432. Now the
door resolves the name at the call, refuses unless every address is public and the port is
587 or 2525, and connects to the address it checked while TLS still checks the NAME. The
relay of the product's own environment (Brevo's in production, `mailpit` in the recette)
is not guarded.

The same test in every product. No test reaches the DNS nor a relay (`mail_relay.RESOLVE`
and `mail_relay.OPEN` are replaced), and nothing is sent.
"""

from __future__ import annotations

import ast
import asyncio
import hashlib
import pathlib
import smtplib
from email.message import EmailMessage

import pytest

from app.core import mail_relay

#: 🔴 THE SAME FILE IN EVERY PRODUCT, Immo's being the reference: Portail360's batch
#: « Noyaux communs à jour » compares each copy and the digest each test pins.
SHARED_CORE_SHA256 = "0a51a315684f535b93918ecaf41e62e5f0b0b47d2eee319edb388226b66c42a8"

APP = pathlib.Path(__file__).resolve().parents[1] / "app"
DOOR = APP / "core" / "mail_relay.py"
PUBLIC_V4 = "93.184.215.14"
PUBLIC_V6 = "2606:2800:21f:cb07:6820:80da:af6b:8b2c"
#: The relay of production, as Alice serves it to the ten scopes (measured 29 Nov 2026).
BREVO = "smtp-relay.brevo.com"

INNER = [
    ("127.0.0.1", 587),
    ("169.254.169.254", 587),
    ("[::1]", 587),
    ("::1", 587),
    ("bases_postgres", 587),
    ("immo_backend", 587),
    ("localhost", 587),
    ("mailpit", 1025),  # the recette's relay, refused when it is not the environment's
    ("relay.inner.example", 587),  # a public-looking name that resolves inside
    ("smtp.example.com:587", 587),
    ("smtp://smtp.example.com", 587),
    ("2130706433", 587),
    (BREVO, 22),
    (BREVO, 25),
    (BREVO, 465),
    (BREVO, 5432),
]


def test_the_mail_relay_core_is_the_shared_one():
    content = DOOR.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == SHARED_CORE_SHA256


def test_every_smtp_connection_goes_through_the_one_door():
    """`smtplib` and `aiosmtplib` are imported by `app/core/mail_relay.py` only: a new
    sending path cannot forget the guard."""
    found: list[str] = []
    for path in sorted(APP.rglob("*.py")):
        if path.resolve() == DOOR.resolve():
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                names = [a.name for a in node.names] + [
                    getattr(node, "module", None) or ""
                ]
                if any(n.split(".")[0] in ("smtplib", "aiosmtplib") for n in names):
                    found.append(f"{path.relative_to(APP).as_posix()}:{node.lineno}")
    assert not found, (
        "An SMTP connection outside `app/core/mail_relay.py`: a relay served by Alice must "
        "pass the guard at every connection.\n" + "\n".join(found)
    )


@pytest.fixture
def dns(monkeypatch):
    table = {
        BREVO: [PUBLIC_V4],
        "relay.inner.example": ["10.0.0.8"],
        "smtp.example.com": [PUBLIC_V4],
    }

    def resolve(host: str, port: int) -> list[str]:
        if host not in table:
            raise OSError("no such name")
        return table[host]

    monkeypatch.setattr(mail_relay, "RESOLVE", resolve)
    return table


class _Socket:
    closed = False

    def close(self) -> None:
        self.closed = True


@pytest.fixture
def wire(monkeypatch):
    """Every socket the door opens, as (address, port); none reaches a relay."""
    opened: list[tuple[str, int]] = []

    def _open(address: str, port: int, timeout):
        opened.append((address, port))
        return _Socket()

    monkeypatch.setattr(mail_relay, "OPEN", _open)
    return opened


@pytest.mark.parametrize(("host", "port"), INNER)
def test_an_inner_relay_is_refused_before_any_connection(dns, wire, host, port):
    with pytest.raises(mail_relay.RelayRefused) as refused:
        mail_relay.open_checked(host, port, 5)
    assert wire == []
    assert "10.0.0" not in str(refused.value)
    assert isinstance(refused.value, OSError), (
        "every sender already catches a refused socket"
    )


def test_brevo_s_relay_is_reached_at_the_address_checked_under_its_name(dns, wire):
    name, sock = mail_relay.open_checked(BREVO, 587, 5)
    assert name == BREVO, "TLS checks the certificate against the name"
    assert wire == [(PUBLIC_V4, 587)] and isinstance(sock, _Socket)
    assert mail_relay.open_checked(BREVO, "2525", 5)[0] == BREVO


def test_a_dns_answer_changed_since_alice_checked_is_not_connected_to(dns, wire):
    dns[BREVO] = [PUBLIC_V4, "192.168.1.20"]  # DNS rebinding: one answer turned inside
    with pytest.raises(mail_relay.RelayRefused) as refused:
        mail_relay.open_checked(BREVO, 587, 5)
    assert refused.value.reason == mail_relay.NOT_PUBLIC and wire == []


def test_a_silent_dns_connects_nowhere(dns, wire):
    with pytest.raises(mail_relay.RelayRefused) as refused:
        mail_relay.open_checked("unknown.example.org", 587, 5)
    assert refused.value.reason == mail_relay.UNRESOLVED and wire == []


def test_the_next_checked_address_is_tried_when_one_does_not_answer(dns, monkeypatch):
    dns[BREVO] = [PUBLIC_V6, PUBLIC_V4]
    tried: list[str] = []

    def _open(address: str, port: int, timeout):
        tried.append(address)
        if address == PUBLIC_V6:
            raise OSError("no IPv6 route")
        return _Socket()

    monkeypatch.setattr(mail_relay, "OPEN", _open)
    assert mail_relay.open_checked(BREVO, 587, 5)[0] == BREVO
    assert tried == [PUBLIC_V6, PUBLIC_V4]


@pytest.mark.parametrize(
    ("host", "port", "environment", "expected"),
    [
        ("mailpit", 1025, ("mailpit", 1025), True),
        ("mailpit", 1025, ("mailpit", "1025"), True),
        (BREVO, 587, ("SMTP-RELAY.BREVO.COM.", None), True),
        ("mailpit", 1025, ("mailpit", 587), False),
        ("mailpit", 1025, ("other", 1025), False),
        ("mailpit", 1025, ("", 1025), False),
        ("mailpit", 1025, None, False),
    ],
)
def test_only_the_environment_s_own_relay_is_left_unguarded(
    host, port, environment, expected
):
    assert mail_relay.is_environment_relay(host, port, environment) is expected


def test_the_smtplib_door_connects_to_the_checked_address(dns, wire, monkeypatch):
    # The connection itself: `_get_socket` is what smtplib.SMTP.connect calls.
    sock = mail_relay._CheckedSMTP()._get_socket(BREVO, 587, 5)
    assert isinstance(sock, _Socket) and wire == [(PUBLIC_V4, 587)]
    with pytest.raises(mail_relay.RelayRefused):
        mail_relay.open_smtp("bases_postgres", 587, timeout=5, environment=(BREVO, 587))
    assert wire == [(PUBLIC_V4, 587)], "nothing more was opened"

    named: list[tuple] = []

    class _Smtp:
        def __init__(self, host, port, timeout):
            named.append((host, port))

    monkeypatch.setattr(smtplib, "SMTP", _Smtp)
    mail_relay.open_smtp("mailpit", 1025, timeout=5, environment=("mailpit", 1025))
    assert named == [("mailpit", 1025)], (
        "the environment's relay, by its name, unguarded"
    )


def test_the_aiosmtplib_door_hands_over_the_checked_socket(dns, wire, monkeypatch):
    aiosmtplib = pytest.importorskip("aiosmtplib")  # three products send with smtplib
    handed: list[dict] = []

    async def _send(message, **kwargs):
        handed.append(kwargs)

    monkeypatch.setattr(aiosmtplib, "send", _send)
    letter = EmailMessage()
    asyncio.run(
        mail_relay.send(
            letter,
            host=BREVO,
            port=587,
            environment=None,
            tls_context=None,
            start_tls=True,
        )
    )
    assert handed[0]["hostname"] == BREVO and "port" not in handed[0]
    assert isinstance(handed[0]["sock"], _Socket) and handed[0]["sock"].closed
    assert "tls_context" in handed[0], "the product's trust store is handed on"
    assert wire == [(PUBLIC_V4, 587)]

    asyncio.run(
        mail_relay.send(
            letter,
            host="mailpit",
            port=1025,
            environment=("mailpit", 1025),
            tls_context=None,
        )
    )
    assert (handed[1]["hostname"], handed[1]["port"]) == ("mailpit", 1025)
    assert "sock" not in handed[1] and wire == [(PUBLIC_V4, 587)]

    with pytest.raises(mail_relay.RelayRefused):
        asyncio.run(
            mail_relay.send(
                letter, host="127.0.0.1", port=587, environment=None, tls_context=None
            )
        )
    assert len(handed) == 2


def test_only_a_silent_relay_may_have_taken_the_letter():
    assert mail_relay.may_have_left(TimeoutError())
    assert mail_relay.may_have_left(ConnectionResetError())
    assert mail_relay.may_have_left(smtplib.SMTPServerDisconnected())
    assert not mail_relay.may_have_left(
        mail_relay.RelayRefused(mail_relay.PORT, BREVO, 22)
    )
    assert not mail_relay.may_have_left(
        smtplib.SMTPAuthenticationError(535, b"refused")
    )
    assert not mail_relay.may_have_left(ConnectionRefusedError())
