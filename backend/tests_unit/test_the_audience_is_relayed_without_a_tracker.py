"""The audience of the public pages (the owner, 30 Nov 2026): a public page's beacon is
relayed to Alice, never stored here, and a visitor who asks not to be followed is not.

Alice decides the rest (robots, devices, sources, the day's hash; LeComptoirAlice
`tests/test_the_audience_is_measured_without_a_tracker.py`). What this product owes:
  * Do Not Track and Global Privacy Control are respected on the server too;
  * a malformed or oversized beacon is dropped, silently (the beacon reads nothing);
  * the relay carries the keys Alice reads, this product's name, the browser's address
    (the last hop the edge appended) and user agent (read there, never written);
  * the relay goes to the door Alice opens, and Alice's silence never raises.
"""

from __future__ import annotations

import json

from fastapi import BackgroundTasks
from starlette.requests import Request

from app.api.v1 import audience
from app.services import alice_client

PHONE_UA = (
    "Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) Mobile/15E148 Safari/604.1"
)


def _request(body: bytes, **headers: str) -> Request:
    sent = {"done": False}

    async def receive():
        if sent["done"]:
            return {"type": "http.disconnect"}
        sent["done"] = True
        return {"type": "http.request", "body": body, "more_body": False}

    raw = [
        (b"user-agent", PHONE_UA.encode()),
        (b"x-forwarded-for", b"198.51.100.4, 203.0.113.9"),
    ]
    raw += [
        (k.replace("_", "-").lower().encode(), v.encode()) for k, v in headers.items()
    ]
    scope = {
        "type": "http",
        "method": "POST",
        "path": "/api/v1/public/audience",
        "headers": raw,
        "query_string": b"",
        "client": ("10.0.0.1", 1234),
        "server": ("product.test", 443),
        "scheme": "https",
    }
    return Request(scope, receive)


BEACON = json.dumps(
    {
        "page": "/",
        "language": "fr",
        "entry": True,
        "referrer": "www.google.fr",
        "utm_source": "newsletter",
        "utm_medium": None,
        "utm_campaign": "noel",
        "ref": None,
    }
).encode()


async def _send(body: bytes, **headers: str) -> tuple[int, list]:
    background = BackgroundTasks()
    response = await audience.record_audience(_request(body, **headers), background)
    return response.status_code, background.tasks


def test_the_door_is_mounted_where_the_page_sends():
    """The page posts to `/api/v1/public/audience` (frontend `lib/audience.ts`)."""
    from fastapi.testclient import TestClient

    from app.main import app

    response = TestClient(app).post(
        "/api/v1/public/audience", content=BEACON, headers={"DNT": "1"}
    )
    assert response.status_code == 204


async def test_a_page_seen_is_relayed_to_alice_after_the_answer():
    status, tasks = await _send(BEACON)
    assert status == 204
    assert len(tasks) == 1
    task = tasks[0]
    assert task.func is alice_client.record_audience_hit
    hit = task.args[0]
    assert hit["product"] == alice_client.PRODUCT
    assert hit["page"] == "/" and hit["entry"] is True and hit["language"] == "fr"
    assert hit["utm_source"] == "newsletter" and hit["referrer"] == "www.google.fr"
    assert hit["address"] == "203.0.113.9"
    assert hit["user_agent"] == PHONE_UA


async def test_do_not_track_is_respected_on_the_server():
    assert await _send(BEACON, dnt="1") == (204, [])


async def test_global_privacy_control_is_respected_on_the_server():
    assert await _send(BEACON, sec_gpc="1") == (204, [])


async def test_a_malformed_beacon_is_dropped_without_an_error():
    assert await _send(b"not json") == (204, [])
    assert await _send(json.dumps({"language": "fr"}).encode()) == (204, [])


async def test_an_oversized_beacon_is_dropped():
    big = json.dumps({"page": "/", "utm_campaign": "x" * 5000}).encode()
    assert await _send(big) == (204, [])


async def test_the_relay_posts_to_the_door_alice_opens(monkeypatch):
    calls: list = []

    async def _call(method, path, **kwargs):
        calls.append((method, path, kwargs.get("json")))
        return {"status": "recorded"}

    monkeypatch.setattr(alice_client, "_call", _call)
    assert await alice_client.record_audience_hit({"product": "x", "page": "/"}) is True
    assert calls == [
        ("POST", "/api/v1/internal/audience/hits", {"product": "x", "page": "/"})
    ]


async def test_alice_s_silence_loses_the_visit_never_raises(monkeypatch):
    async def _silent(method, path, **kwargs):
        return None

    monkeypatch.setattr(alice_client, "_call", _silent)
    assert (
        await alice_client.record_audience_hit({"product": "x", "page": "/"}) is False
    )


def test_the_relayed_keys_are_the_ones_alice_reads():
    """READ BY: LeComptoirAlice, backend/app/api/v1/audience.py (`AudienceHitIn`). An
    unread key comes back empty without an error on either side: renaming one here means
    renaming it there."""
    alice_hit = {
        "product",
        "page",
        "referrer",
        "utm_source",
        "utm_medium",
        "utm_campaign",
        "ref",
        "language",
        "entry",
        "address",
        "user_agent",
    }
    sent = set(audience.AudienceHitIn.model_fields) | {
        "product",
        "address",
        "user_agent",
    }
    assert sent == alice_hit
