"""This product's sending configuration is the shared core `comm_config.py` (30 Nov 2026).

🔴 FIVE COPIES, ONE LINE APART. BTP, Compta, Invest, PDF and Syndic each carried
`app/services/comm_config.py` (Alice first, the environment second; an empty value replaces
nothing; a relay Alice refuses is no relay): the same module, but for the product's code,
which only named the product in a log line, and a paragraph of Invest. A fix made in one
stayed in one. It is now a shared core, the same file byte for byte, BTP's being the
reference: this test pins its SHA-256, and Portail360's batch « Noyaux communs à jour »
compares every copy and every pinned digest with BTP's.

What belongs to the product stays out of the core: the scope it asks Alice for, here.
"""

from __future__ import annotations

import ast
import hashlib
import pathlib

#: 🔴 THE SAME FILE IN EVERY PRODUCT THAT CARRIES IT, BTP's being the reference.
SHARED_CORE_SHA256 = "642a706b42e04209f0f14f04b9ae5d8d967511b794c26f133e1b60f0d6d5223d"

APP = pathlib.Path(__file__).resolve().parents[1] / "app"
CORE = APP / "services" / "comm_config.py"
#: This product's scope in Alice's registry.
SCOPE = "invest"


def test_the_comm_config_core_is_the_shared_one():
    content = CORE.read_bytes().replace(b"\r\n", b"\n")
    assert hashlib.sha256(content).hexdigest() == SHARED_CORE_SHA256


def test_the_core_names_no_product():
    """A product's code inside the core would make the copies differ again."""
    text = CORE.read_text(encoding="utf-8")
    for code in ("btp", "compta", "invest", "pdf", "syndic"):
        assert f'"{code}"' not in text, code
    assert "_APP" not in text


def test_the_product_asks_alice_for_its_own_scope():
    """The scope the configuration is read for lives in `alice_client.comm_config`."""
    tree = ast.parse((APP / "services" / "alice_client.py").read_text(encoding="utf-8"))
    (function,) = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.AsyncFunctionDef) and node.name == "comm_config"
    ]
    asked = [
        value.value
        for node in ast.walk(function)
        if isinstance(node, ast.Dict)
        for key, value in zip(node.keys, node.values, strict=True)
        if isinstance(key, ast.Constant)
        and key.value == "app"
        and isinstance(value, ast.Constant)
    ]
    assert asked == [SCOPE]
