"""The PDF renderer loads nothing: no address of the network, no file of the server's disk.

🔴 XHTML2PDF IS AN HTTP CLIENT AND A FILE READER (sweep of 4 Dec 2026, the same defect the
sister products closed on 1 Dec). Called without a `link_callback`, `pisa.CreatePDF`
fetched every `http(s)://` address an `<img>` or a style sheet of the HTML named, from this
product's server, internal addresses included, and read any `file:///` or plain path from
its disk into the document (measured on `origin/main`: one request to a local server per
statement rendered, and a picture of the server's disk printed in the PDF).

The statement is autoescaped, so a name typed by a user cannot open a tag today; the
callback is the second line, should markup ever reach a template: the statement of this
product loads no resource at all (no image, no style sheet, no web font), so anything but an
inline `data:` URI becomes an empty image, never a request nor a read.

Three guards: the rendering itself against a probe server and a file of the disk, the
callback's answer for each kind of address, and the source (every `CreatePDF` of `app/`
passes the callback, a guard that is also run against a source that breaks it).
"""

from __future__ import annotations

import ast
import struct
import threading
import uuid
import zlib
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import pytest

from app.services import statement_pdf
from app.services.statement_service import Statement

APP = Path(__file__).resolve().parents[1] / "app"


class _Probe(BaseHTTPRequestHandler):
    hits: list[str] = []

    def do_GET(self):  # noqa: N802 - the name http.server calls
        _Probe.hits.append(self.path)
        self.send_response(200)
        self.send_header("Content-Type", "image/gif")
        self.end_headers()
        self.wfile.write(b"GIF89a\x01\x00\x01\x00\x00\x00\x00;")

    def log_message(self, *args):
        pass


@pytest.fixture
def probe():
    """A server on this machine only: what the renderer asks it is what it would ask an
    internal address."""
    _Probe.hits = []
    server = HTTPServer(("127.0.0.1", 0), _Probe)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()


def _png(width: int, height: int) -> bytes:
    """A grey PNG of an unusual size: the PDF names that size only if it read the file."""

    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    rows = b"".join(b"\x00" + b"\x80" * width for _ in range(height))
    header = struct.pack(">IIBBBBB", width, height, 8, 0, 0, 0, 0)
    return (
        b"\x89PNG\r\n\x1a\n"
        + chunk(b"IHDR", header)
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


def _statement() -> Statement:
    return Statement(
        investor_id=uuid.uuid4(), investor_name="Martine Durand", year=2025
    )


def _render_with(monkeypatch, markup: str) -> bytes:
    """The statement as rendered, with `markup` slipped into its HTML: what a template
    would hand the renderer should a value ever reach it as markup."""
    original = statement_pdf.render_html

    def with_markup(*args, **kwargs):
        return original(*args, **kwargs).replace("</body>", markup + "</body>", 1)

    monkeypatch.setattr(statement_pdf, "render_html", with_markup)
    return statement_pdf.render_pdf(_statement(), {})


def test_rendering_a_statement_requests_no_address(monkeypatch, probe):
    pdf = _render_with(
        monkeypatch,
        f'<img src="{probe}/statement.png"><link rel="stylesheet" href="{probe}/s.css">',
    )
    assert pdf.startswith(b"%PDF")
    assert _Probe.hits == []


def test_rendering_a_statement_reads_no_file_of_the_disk(monkeypatch, tmp_path):
    picture = tmp_path / "server.png"
    picture.write_bytes(_png(37, 23))
    for src in (picture.as_uri(), str(picture)):
        pdf = _render_with(monkeypatch, f'<img src="{src}">')
        assert pdf.startswith(b"%PDF")
        assert b"/Width 37" not in pdf, src


@pytest.mark.parametrize(
    "uri",
    [
        "http://127.0.0.1:8000/x.png",
        "https://169.254.169.254/latest/meta-data/",
        "//127.0.0.1/x.png",
        "file:///etc/passwd",
        "/app/.env",
        "C:/Windows/win.ini",
        "",
    ],
)
def test_anything_but_an_inline_resource_is_an_empty_image(uri):
    assert statement_pdf._resource(uri, None) == statement_pdf._NOTHING


def test_an_inline_resource_is_left_as_it_is():
    inline = "data:image/gif;base64,R0lGODlhAQABAAAAACw="
    assert statement_pdf._resource(inline, None) == inline
    assert statement_pdf._resource(" DATA:image/gif;base64,R0lGODlhAQABAAAAACw=") == (
        "DATA:image/gif;base64,R0lGODlhAQABAAAAACw="
    )


# --- the source: every call to the renderer hands it the callback -----------------------

_RENDERERS = {"CreatePDF", "pisaDocument"}


def _calls_without_callback(source: str, name: str) -> list[str]:
    found = []
    for node in ast.walk(ast.parse(source)):
        if not isinstance(node, ast.Call):
            continue
        func = node.func
        called = (
            func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
        )
        if called in _RENDERERS and not any(
            k.arg == "link_callback" for k in node.keywords
        ):
            found.append(f"{name}:{node.lineno}")
    return found


def test_every_call_to_the_renderer_passes_the_callback():
    missing = []
    renderers = 0
    for path in sorted(APP.rglob("*.py")):
        source = path.read_text(encoding="utf-8")
        renderers += source.count("CreatePDF(")
        missing += _calls_without_callback(source, path.relative_to(APP).as_posix())
    assert renderers, "no call to the renderer found: the guard reads the wrong folder"
    assert missing == [], f"pisa.CreatePDF without link_callback: {missing}"


def test_the_source_guard_can_fail():
    broken = (
        "from xhtml2pdf import pisa\npisa.CreatePDF(html, dest=out, encoding='utf-8')\n"
    )
    assert _calls_without_callback(broken, "broken.py") == ["broken.py:2"]
    held = "pisa.CreatePDF(html, dest=out, link_callback=_resource)\n"
    assert _calls_without_callback(held, "held.py") == []
