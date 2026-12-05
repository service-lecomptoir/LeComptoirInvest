"""The plan is paid by the month, the quarter, the half-year or the year (the owner, 1 Dec 2026).

The owner wants a small rate taken off a period paid in advance, the rates set in a view of
Alice and never in the code. This product relays, on Le Comptoir Immo's contract: the terms
and their prices are Alice's (her offer), the choice goes to Alice (`billing/term`), the
subscriber alone chooses, the choice is journaled, and no rate is written in its code.
"""

from __future__ import annotations

import pathlib
import re
import uuid
from types import SimpleNamespace

import pytest
from fastapi import HTTPException

from app.api.v1 import billing
from app.services.alice_client import AliceRefused, AliceUnavailable


def _user(subscriber: bool = True) -> SimpleNamespace:
    return SimpleNamespace(
        id=uuid.uuid4(),
        email="titulaire@example.test",
        account_name="Titulaire",
        subscriber_flag=subscriber,
    )


@pytest.fixture
def alice(monkeypatch):
    calls: list[tuple] = []
    answers: dict = {
        "term": {"billing_months": 3, "starts_on": "2027-04-01", "waiting": True},
    }
    journal: list[tuple] = []

    async def billing_call(method, action, user_id, json=None, strict=True):
        calls.append((method, action, json))
        answer = answers[action]
        if isinstance(answer, Exception):
            raise answer
        return answer

    async def journaled(user, action, details):
        journal.append((action, details))

    monkeypatch.setattr(billing.alice_client, "billing", billing_call)
    monkeypatch.setattr(billing, "_journal", journaled)
    # Who holds the licence is this product's own rule: the test names it directly.
    monkeypatch.setattr(billing, "_holds", lambda user: user.subscriber_flag)
    # Alice files the licence under the firm (`_payer`): the subscriber's own id here.
    monkeypatch.setattr(billing, "_payer", lambda user: user.id)
    return SimpleNamespace(calls=calls, answers=answers, journal=journal)


async def test_the_subscriber_s_term_goes_to_alice_and_is_journaled(alice):
    answer = await billing.choose_term(billing._TermIn(billing_months=3), user=_user())
    assert answer["starts_on"] == "2027-04-01"
    assert alice.calls == [("POST", "term", {"billing_months": 3})]
    assert alice.journal == [
        ("subscription.term_chosen", {"billing_months": 3, "starts_on": "2027-04-01"})
    ]


async def test_only_the_subscriber_chooses_the_term(alice):
    with pytest.raises(HTTPException) as refused:
        await billing.choose_term(billing._TermIn(billing_months=12), user=_user(False))
    assert refused.value.status_code == 403
    assert alice.calls == [] and alice.journal == []


@pytest.mark.parametrize(
    ("refusal", "code"),
    [
        (AliceRefused("Cette durée…", status=422), 422),
        (AliceRefused("Réglez…", status=409), 409),
        (
            AliceUnavailable("Le service d'abonnement est indisponible."),
            503,
        ),
    ],
)
async def test_a_term_alice_refuses_is_said_and_nothing_is_journaled(
    alice, refusal, code
):
    alice.answers["term"] = refusal
    with pytest.raises(HTTPException) as refused:
        await billing.choose_term(billing._TermIn(billing_months=6), user=_user())
    assert refused.value.status_code == code
    assert alice.journal == []


async def test_a_term_without_a_licence_is_refused(alice):
    alice.answers["term"] = None
    with pytest.raises(HTTPException) as refused:
        await billing.choose_term(billing._TermIn(billing_months=3), user=_user())
    assert refused.value.status_code == 404 and alice.journal == []


def test_a_term_is_one_to_twelve_months():
    with pytest.raises(ValueError):
        billing._TermIn(billing_months=0)
    with pytest.raises(ValueError):
        billing._TermIn(billing_months=24)


_ROOT = pathlib.Path(__file__).resolve().parents[2]
_WORDS = re.compile(r"\bdiscount|\bremises?\b|\bristourne|[ée]conomis", re.IGNORECASE)
_RATES = re.compile(
    r"\b(?:5|10|15)(?:[.,]0+)?\s*%|[:=]\s*(?:5|10|15)(?:\.0+)?\b|\b0?\.(?:05|15|85|95)\b"
)


def test_no_rate_of_a_term_is_written_in_the_code():
    """A line of this product that speaks of a rate never carries one of the starting rates
    as a number: Alice holds them."""
    found = []
    for folder, suffixes in (
        (_ROOT / "backend" / "app", (".py",)),
        (_ROOT / "frontend" / "src", (".ts", ".tsx")),
    ):
        for path in folder.rglob("*"):
            if path.suffix not in suffixes or ".test." in path.name:
                continue
            for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                if _WORDS.search(line) and _RATES.search(line):
                    found.append(f"{path.relative_to(_ROOT)}:{n}: {line.strip()}")
    assert found == []
