"""The audience of the public pages (the owner, 30 Nov 2026): measured at home, without a
tracker, one code for every shop window (LeComptoirAlice `backend/app/services/audience.py`).

A public page sends « this page was seen » with `navigator.sendBeacon`
(`frontend/src/lib/audience.ts`): as text, so no preflight, and nothing waits for the
answer. The visit is relayed to Alice after the answer (`alice_client.record_audience_hit`),
who tells robots apart, reads the kind of device and keeps no address. Nothing is stored
here.

Always 204: the beacon reads nothing back, and a malformed one, a refusal or Alice's
silence change nothing for the visitor.
"""

from __future__ import annotations

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    HTTPException,
    Request,
    Response,
    status,
)
from pydantic import BaseModel, Field

from app.core import audit
from app.core.visitor_window import VisitorWindow
from app.services import alice_client

router = APIRouter(prefix="/public", tags=["public"])

#: The largest beacon read: a page, a language and five short labels.
_BODY_MAX = 2048


class ArrivalIn(BaseModel):
    """Where a visitor came from, as the public page read it from its own address and kept
    in memory, never on the device (`frontend/src/lib/audience.ts`): the referring site's
    HOST, a campaign's `utm_*`, a partner's or a sponsor's code. Alice cleans and labels
    it. Carried by each page seen (below) and by the sign-up form (`public.py`)."""

    referrer: str | None = Field(None, max_length=255)
    utm_source: str | None = Field(None, max_length=80)
    utm_medium: str | None = Field(None, max_length=80)
    utm_campaign: str | None = Field(None, max_length=80)
    ref: str | None = Field(None, max_length=80)


class AudienceHitIn(ArrivalIn):
    """One public page seen, as the page's beacon sends it, with the visit's arrival."""

    page: str = Field(..., max_length=120)
    language: str | None = Field(None, max_length=8)
    entry: bool = False


#: A visitor reads a handful of pages a minute; a robot hammering the door is refused.
_window = VisitorWindow(60)


def rate_limited(request: Request) -> None:
    """Refuse the sixty-first page seen of a minute from the same visitor (429)."""
    if not _window.admit(request):
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS)


def audience_refused(request: Request) -> bool:
    """The browser asked not to be followed: Do Not Track or Global Privacy Control. The
    page already sends nothing then; read again here, so the rule holds on the server."""
    return request.headers.get("dnt") == "1" or request.headers.get("sec-gpc") == "1"


@router.post(
    "/audience",
    status_code=204,
    dependencies=[Depends(rate_limited)],
    summary="A public page was seen (audience)",
)
async def record_audience(request: Request, background: BackgroundTasks) -> Response:
    if audience_refused(request):
        return Response(status_code=204)
    raw = await request.body()
    if len(raw) > _BODY_MAX:
        return Response(status_code=204)
    try:
        hit = AudienceHitIn.model_validate_json(raw)
    except ValueError:
        return Response(status_code=204)
    address = audit.client_address(request)
    agent = request.headers.get("user-agent") or ""
    background.add_task(
        alice_client.record_audience_hit,
        {
            **hit.model_dump(),
            "product": alice_client.PRODUCT,
            "address": None if address == "unknown" else address[:64],
            "user_agent": agent[:500] or None,
        },
    )
    return Response(status_code=204)
