"""A distribution is decided once: `distributions.decision_key`.

The decision a row belongs to, named by the screen once per proposal: the same decision
sent twice (a second click, a replayed request) finds its rows instead of writing them
again (17 Nov loop, measured on 6 Dec 2026).

⚠️ EXISTING ROWS STAY NULL: no decision named itself before this column, and none is
invented for them.

⚠️ IDEMPOTENT: the column and its index are added only when they are missing.

Revision ID: 0019_a_distribution_is_decided_once
Revises: 0018_the_firm_chooses_the_language_of_its_letters
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects.postgresql import UUID as PGUUID

from alembic import op

revision: str = "0019_a_distribution_is_decided_once"
down_revision: str | None = "0018_the_firm_chooses_the_language_of_its_letters"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

INDEX = "ix_distributions_decision_key"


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
    if not _has_column("distributions", "decision_key"):
        op.add_column(
            "distributions",
            sa.Column("decision_key", PGUUID(as_uuid=True), nullable=True),
        )
    op.execute(f"CREATE INDEX IF NOT EXISTS {INDEX} ON distributions (decision_key)")


def downgrade() -> None:
    op.execute(f"DROP INDEX IF EXISTS {INDEX}")
    if _has_column("distributions", "decision_key"):
        op.drop_column("distributions", "decision_key")
