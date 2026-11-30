"""A screen never says it is empty before it knows (the owner, 29 Nov 2026).

On Immo's « Pilotage du patrimoine », « Aucune alerte réglée. » showed alone on opening, then
the real board arrived above it. The owner: « on ne doit plus avoir ça, et fais un check
partout » ; « Tu dois savoir anticiper ces cas à l'avenir ». The census of that day found
the same defect in several products: a list held in ``useState([])``, or a count in
``useState(0)``, filled by a request and drawn as « Aucun… », « (0) » on the first render,
before its request had even left.

The rule this guard holds on every source of the front (read from its SOURCE, like the other
guards of this house, because Invest's front has no test runner): a list or a count READ
FROM THE SERVER starts unknown, ``null``, and the screen draws it as empty only once it is
read. Recognised as honest without a name:

- the empty state is the ``else`` of a loading flag that starts ``true``
  (``{loading ? <Chargement/> : items.length === 0 ? <Aucun/> : …}``), or the same line tests
  that flag, or an early ``if (loading) return …`` stands before it;
- the block draws nothing while empty (``if (x.length === 0) return null``);
- a control switched off while there is nothing (``disabled: x.length === 0``).

Anything else is named in ``HONEST`` with the reason it is honest; a name that no longer
matches anything fails, so the list only shrinks. The same guard lives in every product
with a front (Immo: ``frontend/src/test/aReadListStartsUnknown.test.ts``).
"""

import re
from pathlib import Path

FRONT_SRC = Path(__file__).resolve().parents[2] / "frontend" / "src"

DECL = re.compile(
    r"const \[(\w+),\s*(set\w+)\]\s*=\s*useState(?:<[^=;]*?>)?\(\s*(\[\]|0)\s*\)"
)
TRUE_FLAG = re.compile(
    r"const \[(\w+),\s*set\w+\]\s*=\s*useState(?:<boolean>)?\(\s*true\s*\)"
)
NULL_STATE = re.compile(
    r"const \[(\w+),\s*(set\w+)\]\s*=\s*useState(?:<[^=;]*?\|\s*null\s*>)?\(\s*null\s*\)"
)
# A null that means « none » rather than « not read yet ».
NOT_A_READING = re.compile(
    r"error|err$|notice|message|msg|editing|selected|chosen|open|busy|confirm|target|draft"
    r"|dialog|modal|toast|flash|deleting|removing|saving|picked|active|hover|focus",
    re.I,
)


def fed_by_an_answer(source: str, setter: str) -> bool:
    """The setter receives a response (``setX(r.data)``, ``setX(await …)``, ``.then(setX)``)."""
    s = re.escape(setter)
    return bool(
        re.search(
            rf"{s}\(\s*\(?\s*(?:r|res|resp|response|data|result)\b|{s}\(\s*\(?\s*\w+\.data\b"
            rf"|{s}\(\s*\(?await\b|then\(\s*{s}\s*\)",
            source,
        )
    )


def empty_before_answer(source: str) -> list[str]:
    """The states of ``source`` initialised empty, filled by a request, and drawn as empty
    without a loading flag that starts ``true`` in front of them."""
    found: list[str] = []
    # A loading flag that starts true, or a reading that starts unknown (null), never an error,
    # a message or a choice, whose null means « none »: tested in front of the draw, either
    # says the screen does not know yet.
    true_flags = set(TRUE_FLAG.findall(source)) | {
        name for name, _ in NULL_STATE.findall(source) if not NOT_A_READING.search(name)
    }
    for m in DECL.finditer(source):
        name, setter, init = m.groups()
        if not fed_by_an_answer(source, setter):
            continue
        n = re.escape(name)
        if init == "0":
            drawn = re.compile(
                rf"count:\s*{n}\b(?!\s*[.?(])|\b{n}\s*(?:===|==)\s*0\s*[?&]"
            )
        else:
            drawn = re.compile(
                rf"(?<![\w.]){n}\.length\s*(?:===|==)\s*0|!{n}\.length\b"
                rf"|(?<![\w.]){n}\.length\s*(?:>\s*0\s*)?\?"
            )
        for d in drawn.finditer(source):
            at = d.start()
            # A draw above the declaration belongs to another component of the file.
            if at < m.start():
                continue
            before = source[max(0, at - 900) : at]
            after = source[at : at + 120]
            if re.match(r"[^\n]*\)\s*return null", after) or re.match(
                r"[^\n]*\?\s*null\s*:", after
            ):
                continue
            line = before[before.rfind("\n") + 1 :]
            up_to = source[m.start() : at]
            honest = any(
                re.search(
                    rf"^\s*(?:\{{|\)\s*:)\s*!?\(?\s*{re.escape(f)}\b[^\n]*\?\s*\(?\s*$",
                    before,
                    re.M,
                )
                or re.search(
                    rf"^\s*\{{\s*{re.escape(f)}\s*&&[^\n]*\(\s*$", before, re.M
                )
                or re.search(rf"\b{re.escape(f)}\b", line)
                or re.search(
                    rf"if \(\s*!?\s*{re.escape(f)}\s*(?:===?\s*null\s*)?"
                    rf"(?:&&[^)]*)?\)\s*\{{?\s*return\b",
                    up_to,
                )
                for f in true_flags
            )
            if honest or re.search(r"disabled(?:=\{|:)\s*[^,}\n]*$", before):
                continue
            found.append(name)
    return found


# `path:state` -> why it is honest.
HONEST: dict[str, str] = {}


def test_the_guard_knows_the_defect():
    faulty = (
        "const [items, setItems] = useState<Item[]>([])\n"
        "useEffect(() => { api.list().then(r => setItems(r.data)) }, [])\n"
        "return items.length === 0 ? <p>Aucun</p> : <List items={items} />\n"
    )
    assert empty_before_answer(faulty) == ["items"]
    count = (
        "const [total, setTotal] = useState(0)\n"
        "useEffect(() => { api.list().then(res => setTotal(res.data.total)) }, [])\n"
        "return <span>{t('x.count', { count: total })}</span>\n"
    )
    assert empty_before_answer(count) == ["total"]
    late_flag = (
        "const [items, setItems] = useState<Item[]>([])\n"
        "const [loading, setLoading] = useState(false)\n"
        "useEffect(() => { setLoading(true); api.list().then(r => setItems(r.data)) }, [])\n"
        "return (\n  <div>\n    {loading ? (\n      <Spinner />\n"
        "    ) : items.length === 0 ? (\n      <p>Aucun</p>\n    ) : <List />}\n  </div>\n)\n"
    )
    assert empty_before_answer(late_flag) == ["items"]
    # « No error yet » is not « read ».
    no_error_yet = (
        "const [lines, setLines] = useState<Line[]>([])\n"
        "const [loadError, setLoadError] = useState<string | null>(null)\n"
        "useEffect(() => { api.list().then(r => setLines(r.data)) }, [])\n"
        "return (\n  <div>\n    {loadError === null && lines.length === 0 && (\n"
        "      <p>Rien</p>\n    )}\n  </div>\n)\n"
    )
    assert empty_before_answer(no_error_yet) == ["lines"]


def test_the_guard_lets_the_honest_shapes_through():
    unknown = (
        "const [items, setItems] = useState<Item[] | null>(null)\n"
        "useEffect(() => { api.list().then(r => setItems(r.data)) }, [])\n"
        "return items == null ? <p>Chargement…</p> : items.length === 0 ? <p>Aucun</p> : <List />\n"
    )
    assert empty_before_answer(unknown) == []
    flagged = (
        "const [items, setItems] = useState<Item[]>([])\n"
        "const [loading, setLoading] = useState(true)\n"
        "useEffect(() => { api.list().then(r => setItems(r.data))\n"
        "  .finally(() => setLoading(false)) }, [])\n"
        "return (\n  <div>\n    {loading ? (\n      <Spinner />\n"
        "    ) : items.length === 0 ? (\n      <p>Aucun</p>\n    ) : <List />}\n  </div>\n)\n"
    )
    assert empty_before_answer(flagged) == []
    hidden = (
        "const [items, setItems] = useState<Item[]>([])\n"
        "useEffect(() => { api.list().then(r => setItems(r.data)) }, [])\n"
        "if (items.length === 0) return null\n"
    )
    assert empty_before_answer(hidden) == []


def test_no_screen_says_empty_before_its_answer():
    found: set[str] = set()
    for path in sorted(FRONT_SRC.rglob("*.tsx")):
        if ".test." in path.name:
            continue
        source = path.read_text(encoding="utf-8").replace("\r\n", "\n")
        rel = path.relative_to(FRONT_SRC).as_posix()
        found.update(f"{rel}:{name}" for name in empty_before_answer(source))
    unexplained = sorted(found - HONEST.keys())
    assert not unexplained, (
        "A list or a count read from the server is drawn as empty before its answer: start it "
        f"at null and say it is loading until it comes, or name it in HONEST: {unexplained}"
    )
    stale = sorted(HONEST.keys() - found)
    assert not stale, f"Named but no longer found (remove the name): {stale}"
