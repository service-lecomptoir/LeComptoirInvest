"""A route names a firm's row by identifier only through `deps.mine_or_404`.

🔴 WHY A GUARD AND NOT A HABIT. Until 29 Nov 2026 each route loaded its row with
`Session.get()` and its own `if row is None: 404`. The per-firm filter injected into every
query (`core.firm_scope`) does not reach `Session.get()` when the row is already in the
session: no query is issued at all. Measured that day with the other firm's rows held in the
session: 25 routes out of 29 handed them over or wrote on them (a KYC verdict, a valuation,
a capital call opened on the neighbour's subscription). A request's session starts empty,
which is why none of it happened; the eight routes that a fresh session did not hold
answered an empty 200 instead of a 404 (a performance, a portfolio, a net asset value of
nothing), or ignored the foreign id and wrote anyway (a payment attributed without its
call). Two routes out of N asked the question out loud (`firm_scope.owns`): this
repository's most expensive defect, a rule applied at one site out of N.

So the question has a name, `mine_or_404`, and this file makes every route ask it:

1. no route module calls `.get(Model, ...)` on a firm's table (scoped or derived);
2. every identifier a route accepts (a `*_id` parameter typed `uuid.UUID`, or a `*_id`
   field of its body) reaches `mine_or_404`, directly, through a local name built from it,
   or through a helper of the same module that does.

Each rule is shown failing on a sample that breaks it, so a guard that stopped looking would
be seen to stop.
"""

from __future__ import annotations

import ast
import pathlib

import app.models  # noqa: F401  (imports every model)
from app.core.firm_scope import DERIVED_TABLES, SCOPED_TABLES
from app.models.base import Base

API = pathlib.Path(__file__).resolve().parents[1] / "app" / "api"
LOADER = "mine_or_404"

#: Route modules whose identifiers are not rows of a firm, each with its reason.
NOT_A_FIRMS_ROW = {
    # 🔴 THE NAMED EXCEPTION: the console's contract reads across firms on purpose
    # (`firm_scope.all_firms`), and its ids are accounts, not a firm's rows.
    "internal_admin.py": "the console's contract, across firms by design",
    # Invoices and credit notes are Alice's: asked under the session's payer, never by an
    # id that could widen it (`billing._payer`).
    "billing.py": "Alice's documents, asked under the session's payer",
}


def _firm_models() -> set[str]:
    """The class names of every model stored in a firm's table."""
    owned = set(SCOPED_TABLES) | set(DERIVED_TABLES)
    return {
        mapper.class_.__name__
        for mapper in Base.registry.mappers
        if mapper.local_table.name in owned
    }


def _is_route(fn: ast.AST) -> bool:
    for deco in getattr(fn, "decorator_list", []):
        call = deco if isinstance(deco, ast.Call) else None
        func = call.func if call else deco
        if (
            isinstance(func, ast.Attribute)
            and isinstance(func.value, ast.Name)
            and func.value.id == "router"
        ):
            return True
    return False


def _gets_on_firm_rows(tree: ast.AST, models: set[str]) -> list[str]:
    """Every `<x>.get(Model, ...)` on a firm's model."""
    found = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr == "get"
            and node.args
            and isinstance(node.args[0], ast.Name)
            and node.args[0].id in models
        ):
            found.append(f"line {node.lineno}: {ast.unparse(node)}")
    return found


def _identifiers(fn) -> list[str]:
    """What a route accepts as an identifier: `*_id` parameters typed as a UUID, and the
    `*_id` fields it reads off its body (a parameter whose type is a `...In` schema)."""
    names = []
    bodies = set()
    for arg in fn.args.args + fn.args.kwonlyargs:
        annotation = ast.unparse(arg.annotation) if arg.annotation else ""
        if arg.arg.endswith("_id") and "UUID" in annotation:
            names.append(arg.arg)
        elif annotation.endswith("In"):
            bodies.add(arg.arg)
    for node in ast.walk(fn):
        if (
            isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name)
            and node.value.id in bodies
            and node.attr.endswith("_id")
        ):
            names.append(ast.unparse(node))
    return sorted(set(names))


def _mentions(node: ast.AST, expression: str) -> bool:
    return any(ast.unparse(sub) == expression for sub in ast.walk(node))


def _reaches_loader(fn, expression: str, helpers: dict, seen=frozenset()) -> bool:
    """Does `expression` reach `mine_or_404` in `fn`, by name, alias or same-module helper?"""
    names = {expression}
    for node in ast.walk(fn):
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target = node.targets[0]
            if isinstance(target, ast.Name) and _mentions(node.value, expression):
                names.add(target.id)
    for node in ast.walk(fn):
        if not isinstance(node, ast.Call):
            continue
        callee = node.func.id if isinstance(node.func, ast.Name) else None
        if callee == LOADER:
            if any(_mentions(arg, name) for arg in node.args for name in names):
                return True
        elif callee in helpers and callee not in seen:
            helper = helpers[callee]
            params = [a.arg for a in helper.args.args + helper.args.kwonlyargs]
            passed = [
                (params[i] if i < len(params) else None, arg)
                for i, arg in enumerate(node.args)
            ] + [(kw.arg, kw.value) for kw in node.keywords]
            for param, value in passed:
                if param and any(_mentions(value, name) for name in names):
                    if _reaches_loader(helper, param, helpers, seen | {callee}):
                        return True
    return False


def _unloaded_identifiers(source: str) -> list[str]:
    tree = ast.parse(source)
    functions = [
        node
        for node in tree.body
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
    ]
    helpers = {fn.name: fn for fn in functions if not _is_route(fn)}
    missing = []
    for fn in functions:
        if not _is_route(fn):
            continue
        for expression in _identifiers(fn):
            if not _reaches_loader(fn, expression, helpers):
                missing.append(f"{fn.name}: {expression}")
    return missing


def _route_modules():
    for path in sorted(API.rglob("*.py")):
        if path.name in NOT_A_FIRMS_ROW:
            continue
        yield path


# ── The rules, on the product ─────────────────────────────────────────────────────────


def test_no_route_reads_a_firms_row_with_session_get():
    models = _firm_models()
    assert {"Investor", "Fund", "CapitalCall", "Distribution"} <= models
    offenders = {
        str(path.relative_to(API)): found
        for path in _route_modules()
        if (found := _gets_on_firm_rows(ast.parse(path.read_text("utf-8")), models))
    }
    assert offenders == {}, (
        "a route reads a firm's row with Session.get(), which the per-firm filter does not "
        f"reach once the row is in the session: use deps.{LOADER}. {offenders}"
    )


def test_every_identifier_a_route_accepts_goes_through_the_loader():
    offenders = {
        str(path.relative_to(API)): found
        for path in _route_modules()
        if (found := _unloaded_identifiers(path.read_text("utf-8")))
    }
    assert offenders == {}, (
        f"a route accepts an identifier that never reaches deps.{LOADER}: another firm's "
        f"id would be read, written on, or silently ignored. {offenders}"
    )


def test_the_routes_still_accept_identifiers():
    """⚠️ A GUARD THAT FINDS NOTHING TO CHECK PASSES FOR EVERYTHING."""
    seen = [
        expression
        for path in _route_modules()
        for fn in ast.walk(ast.parse(path.read_text("utf-8")))
        if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)) and _is_route(fn)
        for expression in _identifiers(fn)
    ]
    assert {"investor_id", "fund_id", "call_id", "data.subscription_id"} <= set(seen)


def test_every_exception_still_exists():
    for name in NOT_A_FIRMS_ROW:
        assert (API / "v1" / name).exists(), f"{name} is gone: drop its exception"


# ── Each rule, shown on the defect it forbids ─────────────────────────────────────────

_GET_ON_A_FIRMS_ROW = """
@router.post("/{investor_id}/kyc")
async def record_verdict(investor_id: uuid.UUID, db: AsyncSession = SESSION):
    investor = await db.get(Investor, investor_id)
    if investor is None:
        raise HTTPException(404, "x")
"""

_QUERY_ID_NEVER_LOADED = """
@router.get("/performance")
async def performance(investor_id: uuid.UUID | None = None, db=SESSION):
    return await performance_service.performance(db, investor_id=investor_id)
"""

_BODY_ID_NEVER_LOADED = """
@router.post("/movements/{movement_id}/attribute")
async def attribute(movement_id: uuid.UUID, data: AttributionIn, db=SESSION):
    movement = await mine_or_404(db, BankMovement, movement_id, "x")
    call = await db.execute(select(CapitalCall).where(CapitalCall.id == data.capital_call_id))
"""

_LOADED_THROUGH_AN_ALIAS_AND_A_HELPER = """
async def _prepared(db, *, scope, investor_id):
    target = scope if scope is not None else investor_id
    return await mine_or_404(db, Investor, target, "x")


@router.get("/statements/{year}")
async def statement(year: int, investor_id: uuid.UUID | None = None, db=SESSION):
    return await _prepared(db, scope=None, investor_id=investor_id)
"""


def test_the_get_rule_sees_session_get_on_a_firms_row():
    found = _gets_on_firm_rows(ast.parse(_GET_ON_A_FIRMS_ROW), _firm_models())
    assert len(found) == 1 and "db.get(Investor, investor_id)" in found[0]


def test_the_identifier_rule_sees_a_query_parameter_never_loaded():
    assert _unloaded_identifiers(_QUERY_ID_NEVER_LOADED) == ["performance: investor_id"]


def test_the_identifier_rule_sees_a_body_field_never_loaded():
    assert _unloaded_identifiers(_BODY_ID_NEVER_LOADED) == [
        "attribute: data.capital_call_id"
    ]


def test_the_identifier_rule_follows_an_alias_and_a_helper_of_the_module():
    assert _unloaded_identifiers(_LOADED_THROUGH_AN_ALIAS_AND_A_HELPER) == []
