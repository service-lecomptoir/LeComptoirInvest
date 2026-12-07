"""Sessions closed on the server: what « Déconnexion » does besides clearing the browser.

The token is a stateless JWT that lives its whole lifetime once issued. Before this, a
sign-out forgot it in the browser only: a copy (a shared computer, a stolen browser
profile) kept opening the account until the token expired. Signing out now writes the
token's session id into `revoked_sessions`, and `api/deps.current_user` refuses it.
"""

from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import delete
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.user import RevokedSession


async def is_closed(db: AsyncSession, claims: dict) -> bool:
    """Was the session of these claims closed by « Déconnexion »? A token issued before
    session ids existed carries none and lives out its own expiry."""
    sid = claims.get("sid")
    return bool(sid) and await db.get(RevokedSession, sid) is not None


async def close(db: AsyncSession, claims: dict | None) -> bool:
    """Closes the session of these claims, and purges the closed sessions whose token has
    expired. An unreadable or expired token (no claims) closes nothing."""
    sid = claims.get("sid") if claims else None
    if not sid or not claims.get("exp"):
        return False
    await db.execute(
        delete(RevokedSession).where(RevokedSession.expires_at < datetime.now(UTC))
    )
    if await db.get(RevokedSession, sid) is None:
        db.add(
            RevokedSession(
                sid=sid, expires_at=datetime.fromtimestamp(claims["exp"], UTC)
            )
        )
    return True


async def spend_once(db: AsyncSession, claims: dict) -> bool:
    """Spends a single-use code (the console's sign-in link): True for the one request
    that spends it, False for any other, before or at the same moment.

    🔴 ONE CONDITIONAL WRITE (the pattern of 6 Dec 2026): the code's `sid` is written in the
    ledger of closed sign-ins, `ON CONFLICT DO NOTHING`. A second request carrying the same
    code waits on the row the first one writes, then writes nothing and is refused; a
    replay later finds the row. The row lives until the code's own expiry, purged with the
    others at each sign-out."""
    sid = claims.get("sid")
    if not sid or not claims.get("exp"):
        return False
    spent = await db.execute(
        insert(RevokedSession)
        .values(sid=sid, expires_at=datetime.fromtimestamp(claims["exp"], UTC))
        .on_conflict_do_nothing(index_elements=[RevokedSession.sid])
        .returning(RevokedSession.sid)
    )
    return spent.scalar_one_or_none() is not None
