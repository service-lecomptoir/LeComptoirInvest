"""A letter or a document that leaves is never written in the language of whoever clicks.

🔴 A MANAGER CLICKS, SOMEBODY ELSE READS. A capital-call notice, its reminder and the annual
statement are read by an investor; a password link, a second-factor letter and a deletion
notice by the holder of an account. Built from the caller's `Accept-Language`
(`i18n.current_lang()`), each would look perfectly normal: same figures, same reference,
same date, in a language its reader may not read. Nothing on the screen would say so.

Three rules, read from the source (the AST, never the comments):

1. **Anything that sends or renders a document opens `use_lang` with the reader's
   language**, and never reads `current_lang()`: a module that calls `mailer.send(` or
   `render_pdf(` holds at least one `use_lang(...)` whose argument is not `current_lang()`,
   and no call to `current_lang()` at all.
2. **What concerns an investor reads ONE answer**, `recipient_language.of_investor`: a
   module that imports `Investor` and writes in somebody's language (`use_lang`,
   `mailer.send`, `render_pdf`) calls it.
3. **Nobody else reads `investor.locale`**: the resolver reads it, the investor routes write
   and serialise it. A third reader is a second copy of the chain, and the second copy is
   always the weaker one (29 Nov 2026: the notice module held the chain, the statement
   borrowed it, and neither had the management company's language).

Each rule is also run against a source that breaks it, so a guard that cannot fail fails.
"""

from __future__ import annotations

import ast
from pathlib import Path

APP = Path(__file__).resolve().parents[1] / "app"

#: The resolver, and the routes that write and serialise the record's field.
MAY_READ_THE_INVESTOR_LOCALE = {
    "services/recipient_language.py",
    "api/v1/investors.py",
}

_SENDS = {"send"}  # `mailer.send(...)`
_RENDERS = {"render_pdf"}


def _modules() -> dict[str, ast.Module]:
    return {
        path.relative_to(APP).as_posix(): ast.parse(path.read_text(encoding="utf-8"))
        for path in sorted(APP.rglob("*.py"))
    }


def _called_name(node: ast.Call) -> str | None:
    func = node.func
    if isinstance(func, ast.Name):
        return func.id
    if isinstance(func, ast.Attribute):
        return func.attr
    return None


def _calls(tree: ast.AST) -> list[ast.Call]:
    return [n for n in ast.walk(tree) if isinstance(n, ast.Call)]


def _sends_or_renders(tree: ast.AST) -> bool:
    for call in _calls(tree):
        name = _called_name(call)
        if name in _RENDERS:
            return True
        if (
            name in _SENDS
            and isinstance(call.func, ast.Attribute)
            and isinstance(call.func.value, ast.Name)
            and call.func.value.id == "mailer"
        ):
            return True
    return False


def _is_current_lang(node: ast.AST) -> bool:
    return isinstance(node, ast.Call) and _called_name(node) == "current_lang"


def _imports_investor(tree: ast.AST) -> bool:
    return any(
        isinstance(n, ast.ImportFrom)
        and n.module == "app.models.investor"
        and any(a.name == "Investor" for a in n.names)
        for n in ast.walk(tree)
    )


def rule_one(tree: ast.AST) -> list[str]:
    """What breaks rule 1 in this module, if it sends or renders."""
    if not _sends_or_renders(tree):
        return []
    wrong: list[str] = []
    readers = [c for c in _calls(tree) if _called_name(c) == "use_lang"]
    if not any(c.args and not _is_current_lang(c.args[0]) for c in readers):
        wrong.append(
            "sends or renders without opening use_lang(<the reader's language>)"
        )
    for call in _calls(tree):
        if _is_current_lang(call):
            wrong.append(f"reads current_lang() at line {call.lineno}")
    return wrong


def rule_two(tree: ast.AST) -> list[str]:
    """What breaks rule 2: writing to an investor without the one answer."""
    if not _imports_investor(tree):
        return []
    writes = _sends_or_renders(tree) or any(
        _called_name(c) == "use_lang" for c in _calls(tree)
    )
    if not writes:
        return []
    asks = any(
        isinstance(c.func, ast.Attribute)
        and c.func.attr == "of_investor"
        and isinstance(c.func.value, ast.Name)
        and c.func.value.id == "recipient_language"
        for c in _calls(tree)
    )
    return (
        [] if asks else ["writes to an investor without recipient_language.of_investor"]
    )


def rule_three(tree: ast.AST) -> list[str]:
    """What breaks rule 3: reading `<investor>.locale`."""
    return [
        f"reads {node.value.id}.locale at line {node.lineno}"
        for node in ast.walk(tree)
        if isinstance(node, ast.Attribute)
        and node.attr == "locale"
        and isinstance(node.ctx, ast.Load)
        and isinstance(node.value, ast.Name)
        and "investor" in node.value.id.lower()
    ]


def test_anything_that_leaves_is_written_in_the_reader_s_language():
    wrong = {
        name: found for name, tree in _modules().items() if (found := rule_one(tree))
    }
    assert wrong == {}, wrong


def test_what_concerns_an_investor_reads_the_one_answer():
    wrong = {
        name: found for name, tree in _modules().items() if (found := rule_two(tree))
    }
    assert wrong == {}, wrong


def test_nobody_else_reads_the_investor_s_language():
    wrong = {
        name: found
        for name, tree in _modules().items()
        if name not in MAY_READ_THE_INVESTOR_LOCALE and (found := rule_three(tree))
    }
    assert wrong == {}, wrong


def test_the_rules_see_what_they_forbid():
    """A guard that cannot fail is a comment: each rule is shown the defect it exists for."""
    clicker = ast.parse(
        "from app.core.i18n import current_lang, use_lang\n"
        "async def f(mailer):\n"
        "    with use_lang(current_lang()):\n"
        "        await mailer.send(to='', subject='', body='')\n"
    )
    assert rule_one(clicker)

    no_language = ast.parse(
        "async def f(mailer):\n    await mailer.send(to='', subject='', body='')\n"
    )
    assert rule_one(no_language)

    own_chain = ast.parse(
        "from app.models.investor import Investor\n"
        "from app.core.i18n import use_lang\n"
        "def f(investor: Investor):\n"
        "    with use_lang(investor.locale or 'fr'):\n"
        "        return render_pdf()\n"
    )
    assert rule_two(own_chain)
    assert rule_three(own_chain)

    the_one_answer = ast.parse(
        "from app.models.investor import Investor\n"
        "from app.core.i18n import use_lang\n"
        "from app.services import recipient_language\n"
        "async def f(db, investor: Investor):\n"
        "    with use_lang(await recipient_language.of_investor(db, investor)):\n"
        "        return render_pdf()\n"
    )
    assert rule_one(the_one_answer) == []
    assert rule_two(the_one_answer) == []
    assert rule_three(the_one_answer) == []
