"""Every French sentence the SERVER composes for a reader, listed from the source.

The server writes its sentences in French and English, side by side: `pick(fr, en)`. A
third language cannot be a third argument at three hundred call sites: Spanish and
Brazilian Portuguese are a CATALOGUE keyed by the French sentence
(`app/core/locales/<lang>.json`), read by `pick` at run time (Le Comptoir Immo's mechanism,
29 Nov 2026 here).

This module is the inventory that keeps such a catalogue complete: it walks the source and
names every French sentence a `pick` may be handed. A guard compares it with each catalogue
(`tests_unit/test_the_server_speaks_four_languages.py`), so a sentence added or reworded in
French cannot ship without its translations.

- A formatted sentence (`pick(f"{n} investisseurs", …)`) is listed as a PATTERN: its
  literal parts with `{0}`, `{1}`… in place of the values. At run time `pick` receives the
  formatted text and matches it against the patterns (`i18n._translate`).
- A sentence joined with `+` is folded: literals, f-strings and the module constants it
  names (`platform_contact.OR_WRITE`, the marker of the contact address, which is still in
  the text when `pick` reads it).

⚠️ WHAT IS NOT LISTED IS NAMED, NOT LEFT. `OPERATOR_ONLY` holds the modules whose
sentences only an operator reads, in a terminal, with no request and therefore always in
French: translating them would be text nobody is ever shown.
"""

from __future__ import annotations

import ast
import importlib
from pathlib import Path

APP = Path(__file__).resolve().parents[1]

#: Modules whose `pick` sentences are read by an operator only, each with its reason.
OPERATOR_ONLY: dict[str, str] = {
    "services/reencrypt.py": (
        "the data-key rotation, run by the owner from a terminal (`python -m`): no request, "
        "no Accept-Language, the default language always"
    ),
}


class _NotFoldable(Exception):
    """A piece of the sentence is decided at run time (a branch, a call)."""


def _module_constants(tree: ast.Module, path: Path) -> dict[str, str]:
    """The string constants a module defines or imports by name, by their name here."""
    out: dict[str, str] = {}
    for node in tree.body:
        if (
            isinstance(node, ast.Assign)
            and len(node.targets) == 1
            and isinstance(node.targets[0], ast.Name)
            and isinstance(node.value, ast.Constant)
            and isinstance(node.value.value, str)
        ):
            out[node.targets[0].id] = node.value.value
        elif isinstance(node, ast.ImportFrom) and node.module and node.level == 0:
            if not node.module.startswith("app."):
                continue
            try:
                module = importlib.import_module(node.module)
            except Exception:  # noqa: BLE001 : an unimportable module names no constant
                continue
            for alias in node.names:
                value = getattr(module, alias.name, None)
                if isinstance(value, str):
                    out[alias.asname or alias.name] = value
    return out


def _fold(node: ast.expr, constants: dict[str, str], slots: list[int]) -> str:
    """The sentence a `pick` argument writes, `{0}`, `{1}`… in place of the values."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        out = []
        for part in node.values:
            if isinstance(part, ast.Constant):
                out.append(str(part.value))
            else:
                out.append("{" + str(slots[0]) + "}")
                slots[0] += 1
        return "".join(out)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        return _fold(node.left, constants, slots) + _fold(node.right, constants, slots)
    if isinstance(node, ast.Name) and node.id in constants:
        return constants[node.id]
    raise _NotFoldable(ast.unparse(node))


def _is_pick(node: ast.Call) -> bool:
    if len(node.args) < 2:
        return False
    f = node.func
    return (isinstance(f, ast.Attribute) and f.attr == "pick") or (
        isinstance(f, ast.Name) and f.id == "pick"
    )


def _calls(path: Path) -> list[tuple[ast.Call, ast.Module]]:
    tree = ast.parse(path.read_bytes().decode("utf-8"))
    return [
        (n, tree) for n in ast.walk(tree) if isinstance(n, ast.Call) and _is_pick(n)
    ]


def _listed(path: Path) -> bool:
    return path.relative_to(APP).as_posix() not in OPERATOR_ONLY


def unfoldable() -> list[str]:
    """The `pick` calls whose French cannot be read from the source (`file:line code`).
    A guard keeps this empty: such a sentence would never reach a catalogue."""
    found: list[str] = []
    for path in sorted(APP.rglob("*.py")):
        if not _listed(path):
            continue
        for call, tree in _calls(path):
            try:
                _fold(call.args[0], _module_constants(tree, path), [0])
            except _NotFoldable as piece:
                found.append(
                    f"{path.relative_to(APP).as_posix()}:{call.lineno} {piece}"
                )
    return found


def server_sentences() -> dict[str, bool]:
    """Every French sentence the server may show a reader, and whether it is a pattern
    (`{0}`, `{1}`… in place of the values) rather than a sentence read as it is."""
    found: dict[str, bool] = {}
    for path in sorted(APP.rglob("*.py")):
        if not _listed(path):
            continue
        calls = _calls(path)
        if not calls:
            continue
        constants = _module_constants(calls[0][1], path)
        for call, _tree in calls:
            slots = [0]
            try:
                text = _fold(call.args[0], constants, slots)
            except _NotFoldable:
                continue
            if text.strip() and any(ch.isalpha() for ch in text):
                found.setdefault(text, slots[0] > 0)
    return found
