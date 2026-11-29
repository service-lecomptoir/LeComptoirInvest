"""The management company chooses the language of its letters.

`users.letter_locale`, read on the company's own row (`firm_of`): one of the product's
languages, or NULL. NULL keeps the fallback in force before this column, the company
account's own language once it has signed in, then French. See
`app/services/recipient_language.py`.

⚠️ EXISTING ROWS STAY NULL: nobody chose anything yet, and writing today's account
language would freeze a value that changes at each sign-in.

⚠️ IDEMPOTENT: the column is added only when it is missing.

Revision ID: 0018_the_firm_chooses_the_language_of_its_letters
Revises: 0017_an_ended_subscription_is_erased
"""

from __future__ import annotations

from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0018_the_firm_chooses_the_language_of_its_letters"
down_revision: str | None = "0017_an_ended_subscription_is_erased"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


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
    if not _has_column("users", "letter_locale"):
        op.add_column(
            "users", sa.Column("letter_locale", sa.String(length=5), nullable=True)
        )


def downgrade() -> None:
    if _has_column("users", "letter_locale"):
        op.drop_column("users", "letter_locale")
