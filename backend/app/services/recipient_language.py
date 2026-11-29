"""The language an investor is written to in: ONE answer, read by every letter and document.

🔴 A MANAGER CLICKS, AN INVESTOR READS. Everywhere else in this product the reader IS the
caller, and the middleware's `Accept-Language` is exactly right. A capital-call notice, its
reminder and the annual statement are read by somebody else, often months later, often
somebody who never signs in. Built from the caller's language they look perfectly normal:
same figures, same reference, same date, in a language the reader may not read.

🔴 ONE FUNCTION, AND A GUARD THAT SAYS SO (`tests_unit/
test_a_letter_never_reads_the_language_of_whoever_clicks.py`). The notice and the statement
each resolved the language through the notice module until 29 Nov 2026; a third sender
writing its own `investor.locale or ...` would have been the weaker copy, as the second copy
always is in this repository.

The order is a decision, not a convenience:

1. **The investor's own account**, once they have signed in. They set it themselves (the
   screen's language at each sign-in, the language button), and their own choice outranks
   whatever the fund typed for them. An account that never signed in has chosen nothing:
   its column holds the default, and that default must not outrank the fund's « es ».
2. **`Investor.locale`**, the « Langue des courriers » the fund recorded on the file. Most
   investors have no portal account, so for most of them this IS the answer. NULL means
   « they never said », never « French ».
3. **The management company's language**: its own account (`users.id` = the firm), once it
   has signed in. A firm working in English writes English to every investor it has not
   tagged one by one, rather than French by default.
4. **French**, the language the letters were written in.

⚠️ `country_code` IS DELIBERATELY NOT IN THAT LIST. Belgium is French and Dutch,
Switzerland French, German and Italian, Canada French and English. A language derived from
a country is wrong for a whole nation of investors at once, and wrong silently.

⚠️ AND NEVER `i18n.current_lang()`: that is the language of whoever clicked.
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core import i18n
from app.models.investor import Investor
from app.models.user import User


async def _chosen_by_account(db: AsyncSession, user_id) -> str | None:
    """An account's language, only once its holder has signed in (a choice, not a default)."""
    if user_id is None:
        return None
    chosen = (
        await db.execute(
            select(User.locale).where(
                User.id == user_id, User.last_login_at.is_not(None)
            )
        )
    ).scalar_one_or_none()
    return i18n.resolve(chosen)


async def of_investor(db: AsyncSession, investor: Investor) -> str:
    """The language this investor's letters and documents are written in."""
    return (
        await _chosen_by_account(db, investor.user_id)
        or i18n.resolve(investor.locale)
        or await _chosen_by_account(db, investor.firm_id)
        or i18n.DEFAULT
    )


__all__ = ["of_investor"]
