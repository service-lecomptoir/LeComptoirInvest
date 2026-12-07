"""A single-use secret serves ONCE, even under two simultaneous requests (6 Dec 2026, the
pattern Market and Séjour corrected the same day).

Two secrets were read, found good, then written « spent »: two requests carrying the same
one at once (a double click, a link replayed while it is being opened) both read « good »
before either wrote, and both went through.

- a backup code of the second factor: two sign-ins for one code. It is now consumed by
  ONE conditional UPDATE (`_spend_backup_codes`, as `_accept_step`);
- a password link: two passwords set, two sessions opened, for one link. The account's row
  is now read `FOR UPDATE`: the second submission waits, then reads the link used.

The race is staged, not hoped for: the first request is held right after its read while
the second one runs in its own session (up to a few seconds: a correct second request waits
on the row the first one holds, and finishes once the first commits). Both sessions commit
for real, as two requests do; what they wrote is removed at the end.
"""

from __future__ import annotations

import asyncio
import uuid
from datetime import UTC, datetime

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

from app.config import get_settings
from app.core import two_factor
from app.core.security import hash_password
from app.models.audit_log import AuditLog
from app.models.two_factor import UserTwoFactor
from app.models.user import MANAGER, User
from app.services import password_link_service, two_factor_service
from tests.conftest import _ASYNC_URL

#: How long the first request waits for the second before going on.
HOLD_SECONDS = 5


@pytest.fixture
async def maker(migrated_schema):
    engine = create_async_engine(
        _ASYNC_URL, connect_args={"server_settings": {"search_path": migrated_schema}}
    )
    yield async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    await engine.dispose()


async def _raced(maker, first_call, second_call, install_hold):
    """Runs `first_call(session)`, held at the point `install_hold` marks while
    `second_call(session)` runs in its own session. Returns both outcomes."""
    state: dict = {"second": None}
    async with maker() as first, maker() as second:

        async def hold(session) -> None:
            if session is first and state["second"] is None:
                state["second"] = asyncio.ensure_future(second_call(second))
                await asyncio.wait({state["second"]}, timeout=HOLD_SECONDS)

        install_hold(hold)
        one = await first_call(first)
        assert state["second"] is not None, "the first request was never held"
        return one, await state["second"]


@pytest.fixture
async def account(maker):
    """An account committed for real, removed with what the race wrote about it."""
    async with maker() as s:
        user = User(
            email=f"usage-unique-{uuid.uuid4().hex[:8]}@example.org",
            hashed_password=hash_password("Ancien-mot-de-passe-42"),
            account_name="Usage unique",
            role=MANAGER,
            must_change_password=False,
        )
        s.add(user)
        await s.commit()
        user_id = user.id
    yield user_id
    async with maker() as s:
        await s.execute(
            text(f"DELETE FROM {AuditLog.__tablename__} WHERE entity_id::text = :i"),
            {"i": str(user_id)},
        )
        await s.execute(
            text(f"DELETE FROM {UserTwoFactor.__tablename__} WHERE user_id = :i"),
            {"i": user_id},
        )
        await s.execute(
            text(f"DELETE FROM {User.__tablename__} WHERE id = :i"), {"i": user_id}
        )
        await s.commit()


async def test_a_backup_code_sent_twice_at_once_serves_once(
    maker, account, monkeypatch
):
    code = "abcde-23456"
    async with maker() as s:
        s.add(
            UserTwoFactor(
                user_id=account,
                secret_encrypted="unused",
                enabled_at=datetime.now(UTC),
                backup_codes_hashed=two_factor.hash_backup_codes(
                    [code], get_settings().SECRET_KEY
                ),
            )
        )
        await s.commit()

    def after_the_read(hold) -> None:
        original = two_factor_service.row_of

        async def row_of(session, user_id):
            row = await original(session, user_id)
            await hold(session)
            return row

        monkeypatch.setattr(two_factor_service, "row_of", row_of)

    async def second_step(session) -> bool:
        user = await session.get(User, account)
        accepted = await two_factor_service.verify_second_step(
            session, user, backup_code=code
        )
        await session.commit()
        return accepted

    outcomes = await _raced(maker, second_step, second_step, after_the_read)

    assert sorted(outcomes) == [False, True]


async def test_a_password_link_submitted_twice_at_once_sets_one_password(
    maker, account, monkeypatch
):
    async with maker() as s:
        token = password_link_service.issue(await s.get(User, account), "reset")

    def after_the_read(hold) -> None:
        original = password_link_service.resolve

        async def resolve(session, tok, **kwargs):
            found = await original(session, tok, **kwargs)
            await hold(session)
            return found

        monkeypatch.setattr(password_link_service, "resolve", resolve)

    def submit(password: str):
        async def call(session) -> str:
            try:
                await password_link_service.consume(session, token, password)
            except password_link_service.PasswordLinkError as exc:
                await session.rollback()
                return exc.reason
            await session.commit()
            return "set"

        return call

    outcomes = await _raced(
        maker,
        submit("Premier-mot-de-passe-42"),
        submit("Second-mot-de-passe-42"),
        after_the_read,
    )

    assert sorted(outcomes) == ["set", "used"]


async def test_a_console_link_exchanged_twice_at_once_opens_one_session(maker, account):
    """The console's sign-in link (7 Dec 2026): its code is spent by one conditional
    write; the second request waits on the row the first one writes, then is refused."""
    import asyncio as _asyncio

    from sqlalchemy import text as _text

    from app.core.security import create_console_link_token, read_console_link_token
    from app.models.user import RevokedSession
    from app.services import session_service

    claims = read_console_link_token(create_console_link_token(str(account)))
    try:
        async with maker() as first, maker() as second:
            one = await session_service.spend_once(first, claims)
            late = _asyncio.ensure_future(session_service.spend_once(second, claims))
            await _asyncio.sleep(0.5)
            await first.commit()
            other = await late
            await second.commit()
        assert sorted([one, other]) == [False, True]
    finally:
        async with maker() as s:
            await s.execute(
                _text(f"DELETE FROM {RevokedSession.__tablename__} WHERE sid = :s"),
                {"s": claims["sid"]},
            )
            await s.commit()
