"""Spanish and Brazilian Portuguese join French and English on the server (the owner,
28 Nov 2026: « oui », Invest speaks the four languages of the other products).

The code carries French and English side by side (`pick(fr, en)`); the two new languages
live in a catalogue keyed by the French sentence (`app/core/locales/<lang>.json`), read by
`pick` at run time, the mechanism of Le Comptoir Immo. Pinned here: how a code resolves
(« es-CO » reads Spanish, « pt » and « pt-br » read Brazilian Portuguese, and « pt-BR » is
never cut to « pt »), what `pick` answers from the catalogue (an exact sentence, a
formatted one matched against its pattern), the fallback (French when the catalogue does
not know a sentence), how figures and days are written, and the ratchet: every French
sentence the server may show a reader has its two translations.
"""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from app.core import display, i18n
from app.core.i18n_sentences import server_sentences


def test_a_code_resolves_to_one_of_ours_or_to_its_base_language():
    assert i18n.resolve("fr") == "fr"
    assert i18n.resolve("en-GB") == "en"
    assert i18n.resolve("es") == "es"
    assert i18n.resolve("es-CO") == "es"
    assert i18n.resolve("ES") == "es"
    assert i18n.resolve("pt-BR") == "pt-BR"
    assert i18n.resolve("pt-br") == "pt-BR"
    assert i18n.resolve("pt") == "pt-BR"
    assert i18n.resolve("pt-PT") == "pt-BR"  # the only Portuguese catalogue there is
    assert i18n.resolve("nl") is None
    assert i18n.resolve("") is None
    assert i18n.resolve(None) is None


def test_a_stored_locale_keeps_its_whole_code():
    """« pt-BR » is a code of its own: cut to two letters it read « pt », unknown, and
    fell back to French, the trap Le Comptoir Immo met on screen on 12 Sept 2026."""
    assert i18n.normalise("pt-BR") == "pt-BR"
    assert i18n.normalise("es-MX") == "es"
    assert i18n.normalise("xx") == "fr"
    assert i18n.normalise(None) == "fr"


def test_the_accept_language_header_picks_the_first_language_we_speak():
    assert i18n.lang_from_accept_language("nl-NL,es-CO;q=0.8,en;q=0.5") == "es"
    assert i18n.lang_from_accept_language("pt-BR,pt;q=0.9") == "pt-BR"
    assert i18n.lang_from_accept_language("nl") == "fr"
    assert i18n.lang_from_accept_language(None) == "fr"


def test_use_lang_normalises_an_account_locale():
    with i18n.use_lang("es-MX"):
        assert i18n.current_lang() == "es"
    with i18n.use_lang("pt"):
        assert i18n.current_lang() == "pt-BR"
    with i18n.use_lang("xx"):
        assert i18n.current_lang() == "fr"


def test_one_list_of_languages_for_the_server_the_screen_and_the_catalogues():
    """THE LIST IS DECLARED ONCE PER SIDE AND HELD EQUAL HERE: `i18n.SUPPORTED` on the
    server, one catalogue file per language on the screen, one catalogue file per language
    the code does not carry in-line. A forgotten side fails here, not in front of a reader."""
    root = Path(i18n.__file__).resolve().parents[3]
    screen = {
        p.stem for p in (root / "frontend" / "src" / "i18n" / "locales").glob("*.json")
    }
    assert screen == set(i18n.SUPPORTED), (screen, i18n.SUPPORTED)
    server_files = {p.stem for p in i18n._LOCALES.glob("*.json")}
    assert server_files == set(i18n.CATALOGUE_LANGS), (
        server_files,
        i18n.CATALOGUE_LANGS,
    )
    assert set(i18n.CATALOGUE_LANGS) == set(i18n.SUPPORTED) - {"fr", "en"}


@pytest.fixture
def catalogue(tmp_path, monkeypatch):
    """A tiny Spanish catalogue of our own, so the test reads the mechanism and not the
    real file: an exact sentence and a pattern whose values swap places."""
    (tmp_path / "es.json").write_text(
        json.dumps(
            {
                "Appel de fonds": "Llamado de capital",
                "{0} a souscrit « {1} ».": "« {1} » fue suscrito por {0}.",
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    monkeypatch.setattr(i18n, "_LOCALES", tmp_path)
    i18n._catalogue.cache_clear()
    yield
    i18n._catalogue.cache_clear()


def test_pick_reads_the_catalogue_exactly_or_through_a_pattern(catalogue):
    with i18n.use_lang("es"):
        assert i18n.pick("Appel de fonds", "Capital call") == "Llamado de capital"
        formatted = f"{'Marie'} a souscrit « {'Fonds A'} »."
        assert i18n.pick(formatted, "...") == "« Fonds A » fue suscrito por Marie."
        # Unknown to the catalogue: French, with its no-break colon.
        assert (
            i18n.pick("Phrase inconnue : oui", "Unknown: yes")
            == "Phrase inconnue : oui"
        )
    with i18n.use_lang("en"):
        assert i18n.pick("Appel de fonds", "Capital call") == "Capital call"
    with i18n.use_lang("fr"):
        assert i18n.pick("Appel de fonds", "Capital call") == "Appel de fonds"


def test_a_missing_catalogue_file_is_french_not_a_crash(tmp_path, monkeypatch):
    monkeypatch.setattr(i18n, "_LOCALES", tmp_path)
    i18n._catalogue.cache_clear()
    try:
        with i18n.use_lang("pt-BR"):
            assert i18n.pick("Bonjour", "Hello") == "Bonjour"
    finally:
        i18n._catalogue.cache_clear()


def test_figures_and_days_are_written_as_each_reader_writes_them():
    """The values never change, only their writing: the dot groups thousands and the comma
    marks decimals in Spanish and Brazilian Portuguese, the sign comes first, the month is
    a word in lowercase after « de »."""
    nb = display.NBSP
    assert display.amount(Decimal("10000"), "EUR", "es") == f"€{nb}10.000,00"
    assert display.amount(Decimal("-1234.5"), "USD", "pt-BR") == f"-US${nb}1.234,50"
    assert (
        display.amount(Decimal("3000000"), "XOF", "pt-BR") == f"F{nb}CFA{nb}3.000.000"
    )
    assert display.number(Decimal("1234.5"), 2, "es") == "1.234,50"
    assert display.day(date(2026, 10, 1), "es") == f"1{nb}de{nb}octubre{nb}de{nb}2026"
    assert display.day(date(2026, 3, 31), "pt-BR") == f"31{nb}de{nb}março{nb}de{nb}2026"
    assert display.percent(Decimal("0.05"), 2, "es") == "5,00%"
    assert display.percent(Decimal("0.05"), 2, "pt-BR") == "5,00%"
    with i18n.use_lang("pt-BR"):
        assert display.amount(Decimal("12.5"), "EUR") == f"€{nb}12,50"


def test_every_pick_can_be_read_from_the_source():
    """A `pick` whose French is decided at run time (a branch, a call inside a `+`) is a
    sentence the inventory cannot list, hence one no catalogue would ever hold: it would
    read in French in Spanish. Two whole `pick`, one per branch, instead."""
    from app.core.i18n_sentences import unfoldable

    assert unfoldable() == []


@pytest.mark.parametrize("lang", ["es", "pt-BR"])
def test_every_server_sentence_has_its_translation(lang):
    """THE RATCHET. A French sentence added to the code (a `pick`) must reach the
    catalogue of each language before it ships, or a Spanish reader is shown French
    without anyone noticing."""
    raw = json.loads((i18n._LOCALES / f"{lang}.json").read_text(encoding="utf-8"))
    missing = sorted(k for k in server_sentences() if k not in raw)
    assert not missing, (
        f"{len(missing)} French sentence(s) without a {lang} translation in "
        f"app/core/locales/{lang}.json: {missing[:10]}"
    )


@pytest.mark.parametrize("lang", ["es", "pt-BR"])
def test_no_catalogue_entry_is_stale_copied_or_loses_a_value(lang):
    """A catalogue entry is a sentence the code still says, translated rather than copied,
    with every value slot of its French (`{0}`, `{write}`…) and nothing else."""
    import re

    raw = json.loads((i18n._LOCALES / f"{lang}.json").read_text(encoding="utf-8"))
    said = server_sentences()
    stale = sorted(k for k in raw if k not in said)
    assert not stale, f"no longer said by the code: {stale[:10]}"
    slot = re.compile(r"\{[a-z_0-9]*\}")
    wrong = [
        k for k, v in raw.items() if sorted(slot.findall(k)) != sorted(slot.findall(v))
    ]
    assert not wrong, f"value slots differ: {wrong[:10]}"
    copied = [k for k, v in raw.items() if k == v and len(k.split()) >= 3]
    assert not copied, f"copied from the French: {copied[:10]}"
