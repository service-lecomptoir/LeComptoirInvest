"""A money write is written once: `request_key` on calls, attributions, deployments and
project returns.

The request a row belongs to, named by the screen once per form: the same request sent
twice (a second click, a replayed request) finds its row instead of writing it again (17
Nov loop, measured on 7 Dec 2026; the distribution's `decision_key`, 0019, did it first).

⚠️ EXISTING ROWS STAY NULL: no request named itself before these columns, and none is
invented for them.

⚠️ IDEMPOTENT: each column and its index are added only when they are missing.

Revision ID: 0020_a_money_write_is_written_once
Revises: 0019_a_distribution_is_decided_once
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID as PGUUID

from alembic import op

revision: str = "0020_a_money_write_is_written_once"
down_revision: str | None = "0019_a_distribution_is_decided_once"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

TABLES = ("capital_calls", "contributions", "deployments", "project_returns")


def _has_column(table: str, name: str) -> bool:
    """⚠️ Looks in the CURRENT schema: `information_schema` covers every visible schema,
    and a probe answering for `public` while `op.*` works elsewhere skips the work."""
    return bool(
        op.get_bind().scalar(
            sa.text(
                "SELECT 1 FROM information_schema.columns "
                "WHERE table_schema = current_schema() "
                "AND table_name = :t AND column_name = :c"
            ),
            {"t": table, "c": name},
        )
    )


def upgrade() -> None:
    for table in TABLES:
        if not _has_column(table, "request_key"):
            op.add_column(
                table, sa.Column("request_key", PGUUID(as_uuid=True), nullable=True)
            )
        op.execute(
            f"CREATE INDEX IF NOT EXISTS ix_{table}_request_key ON {table} (request_key)"
        )


def downgrade() -> None:
    for table in TABLES:
        op.execute(f"DROP INDEX IF EXISTS ix_{table}_request_key")
        if _has_column(table, "request_key"):
            op.drop_column(table, "request_key")
