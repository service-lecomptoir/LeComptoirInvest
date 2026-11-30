"""The relay Alice serves is reached through the one door, and a relay she refuses to serve
is no relay (the owner's carte blanche, security, 29 Nov 2026).

🔴 THE RISK. The mailer connected to the host Alice served as written, from this
product's server, with the relay's login. Now `mail_relay.send` checks it at the call and
reaches it at the checked address under its name; the installation's own relay
(`ENVIRONMENT_RELAY`: Brevo's from the shared store in production) is not guarded. And
when Alice refuses to serve a typed relay (`smtp_refused`), no relay is used at all, never
the environment's in its place.

No test reaches the DNS nor a relay (the door's resolver and socket are replaced), and
nothing is sent (`aiosmtplib.send` is replaced).
"""

from __future__ import annotations

import logging

import aiosmtplib
import pytest

from app.core import mail_relay
from app.services import comm_config, mailer
from app.services.comm_config import EffectiveComm

BREVO = "smtp-relay.brevo.com"
ENV = {
    "SMTP_HOST": BREVO,
    "SMTP_PORT": 587,
    "SMTP_USER": "env-login",
    "SMTP_PASSWORD": "env-password",
    "SMTP_FROM_EMAIL": "bonjour@example.test",
    "SMTP_FROM_NAME": "Le Comptoir",
    "SMTP_TLS": True,
    "ENVIRONMENT_RELAY": (BREVO, 587),
}


async def _send(monkeypatch) -> None:
    await mailer.send(
        to="dest@example.test", subject="Objet", body="Bonjour", html="<p>B</p>"
    )


def test_a_relay_alice_refuses_to_serve_is_no_relay_never_the_environment_s(caplog):
    served = {
        "smtp_host": "",
        "smtp_user": "",
        "smtp_password": "",
        "smtp_refused": "Le serveur SMTP enregistré dans Alice n'est pas un serveur public.",
    }
    with caplog.at_level(logging.ERROR, logger=comm_config.logger.name):
        merged = comm_config._merge(dict(ENV), served)
    assert merged["SMTP_HOST"] == "", "the environment's relay must not take its place"
    assert not EffectiveComm(**merged).can_send
    assert "n'est pas un serveur public" in caplog.text


def test_an_empty_host_without_a_refusal_still_keeps_the_environment_s():
    merged = comm_config._merge(dict(ENV), {"smtp_host": "", "smtp_refused": ""})
    assert merged["SMTP_HOST"] == BREVO


def test_alice_never_lays_her_values_over_the_environment_s_own_relay():
    merged = comm_config._merge(
        dict(ENV), {"smtp_host": "relay.example.test", "smtp_port": 2525}
    )
    assert merged["ENVIRONMENT_RELAY"] == (BREVO, 587)
    assert (merged["SMTP_HOST"], merged["SMTP_PORT"]) == ("relay.example.test", 2525)


@pytest.fixture
def wire(monkeypatch):
    """What reaches aiosmtplib, and what the door resolved and opened."""
    out: dict[str, list] = {"smtp": [], "opened": []}

    async def _send(message, **kwargs):
        out["smtp"].append(kwargs)

    class _Socket:
        def close(self) -> None:
            return None

    def _resolve(host: str, port: int) -> list[str]:
        if host.endswith(".test"):
            return ["93.184.215.14"]
        raise OSError("no DNS in the tests")

    def _open(address: str, port: int, timeout):
        out["opened"].append((address, port))
        return _Socket()

    monkeypatch.setattr(aiosmtplib, "send", _send)
    monkeypatch.setattr(mail_relay, "RESOLVE", _resolve)
    monkeypatch.setattr(mail_relay, "OPEN", _open)
    return out


def _alice_serves(monkeypatch, host: str, port: int = 587) -> None:
    async def _effective():
        return EffectiveComm(**{**ENV, "SMTP_HOST": host, "SMTP_PORT": port})

    monkeypatch.setattr(mailer, "get_effective_comm", _effective)


@pytest.mark.parametrize(
    ("host", "port"),
    [
        ("bases_postgres", 587),
        ("169.254.169.254", 587),
        ("relay.test", 22),
        ("relay.test", 465),
    ],
)
async def test_an_inner_relay_served_by_alice_is_never_reached(
    monkeypatch, wire, host, port
):
    _alice_serves(monkeypatch, host, port)
    with pytest.raises(mailer.MailNotSent):
        await _send(monkeypatch)
    assert wire["smtp"] == [] and wire["opened"] == []


async def test_a_typed_relay_is_reached_at_the_checked_address_under_its_name(
    monkeypatch, wire
):
    _alice_serves(monkeypatch, "relay.test", 2525)
    await _send(monkeypatch)
    (sent,) = wire["smtp"]
    assert sent["hostname"] == "relay.test" and "port" not in sent and sent["sock"]
    assert wire["opened"] == [("93.184.215.14", 2525)]


async def test_production_s_relay_is_reached_by_its_name_as_before(monkeypatch, wire):
    # Production, measured 29 Nov 2026: Alice serves Brevo's relay on 587, and the shared
    # store of this installation names the same one.
    _alice_serves(monkeypatch, BREVO, 587)
    await _send(monkeypatch)
    (sent,) = wire["smtp"]
    assert (sent["hostname"], sent["port"]) == (BREVO, 587) and "sock" not in sent
    assert sent["username"] == "env-login" and wire["opened"] == []
