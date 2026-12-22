"""Detail-page form rows and the form-answer gate after ASIK's 2026-12-22 change.

Seen live (BONANG I): a Pelayanan-oleh-Nakes row is now 3 cells — layanan,
Status, Aksi — with no Diperiksa column, so "Aksi is children[3]" found no Nakes
row at all (8 of 29 forms detected, every Nakes form silently skipped). And the
form page fetches answers via `.../form-get-one`, not `get/skrining-layanan`, so
the answer gate refused every form. Offline: static HTML in headless Chromium.

Run:  cd scrapers/asik_sync && ../../backend/.venv/bin/python -m pytest tests/test_nakes_rows.py
"""
import os
import sys

_SYNC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _SYNC_DIR)
sys.path.insert(0, os.path.join(os.path.dirname(_SYNC_DIR), "asik"))

import pytest
from helpers import ssi
from playwright.sync_api import sync_playwright
from sync import (
    _click_input_data,
    _enumerate_forms,
    _flip_diperiksa_toggle,
    _wait_input_data_button,
)

_CLICK = "<script>function hit(n){ window.__hit = n; }</script>"
_MANDIRI = (
    "<table><tr><td>Demografi Dewasa Laki-Laki</td><td>Belum</td>"
    "<td><button onclick=\"hit('demografi')\">Input Data</button></td></tr></table>"
)


def _rows(names):
    return "".join(
        f'<div class="w-full grid grid-cols-5 py-4"><div class="col-span-2">{name}</div>'
        f'<div class="text-center">Belum Pemeriksaan</div>'
        f'<div class="flex"><button class="btn-outline-primary" onclick="hit(\'{name}\')">'
        f'<div><div>Input Data</div></div></button></div></div>'
        for name in names
    )


def _nakes_new(rows, group="Layanan Penyakit Tropis Terabaikan", header=True):
    """The 2026-12-22 layout as seen live: a header row, then per accordion a
    <button> followed by a wrapper whose paket rows (layanan | Status | Aksi)
    are direct siblings."""
    head = (
        '<div><span>(0/20)</span><div class="w-full grid grid-cols-5"><div class="col-span-2">Layanan</div>'
        '<div>Status</div><div>Aksi</div></div></div>'
    ) if header else ""
    return f"{head}<div><button>{group}</button><div><div class=\"space-y-2\">{_rows(rows)}</div></div></div>"


def _nakes_old(name, checked):
    """The layout before: layanan | Diperiksa checkbox | Status | Aksi."""
    c = " checked" if checked else ""
    return (
        f'<div class="grid grid-cols-5"><div class="col-span-2">{name}</div>'
        f'<div><label><input type="checkbox"{c} onclick="hit(\'toggle\')"></label></div>'
        f'<div>Belum</div><div><button onclick="hit(\'{name}\')">Input Data</button></div></div>'
    )


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        b = p.chromium.launch(headless=True)
        yield b
        b.close()


@pytest.fixture
def page(browser):
    pg = browser.new_page()
    yield pg
    pg.close()


def _html(*parts):
    return "<html><body>" + "".join(parts) + _CLICK + "</body></html>"


def test_three_cell_nakes_rows_are_found(page):
    page.set_content(_html(_MANDIRI, _nakes_new(["Pemeriksaan Penyakit Kusta", "Pemeriksaan Penyakit Skabies"])))
    forms = _enumerate_forms(page)
    assert [(f["kind"], f["layanan"]) for f in forms] == [
        ("mandiri", "Demografi Dewasa Laki-Laki"),
        ("nakes", "Pemeriksaan Penyakit Kusta"),
        ("nakes", "Pemeriksaan Penyakit Skabies"),
    ]
    nakes = [f for f in forms if f["kind"] == "nakes"]
    assert all(f["needs_toggle"] is False for f in nakes)  # no Diperiksa column any more


def test_every_row_gets_its_accordion_not_the_row_above(page):
    # Live, the 2nd row's parent read as the 1st row's name — and the parent is
    # the fallback section match, so Frambusia could take Kusta's values.
    page.set_content(_html(
        _nakes_new(["Pemeriksaan Penyakit Kusta", "Pemeriksaan Penyakit Frambusia", "Skabies"]),
        _nakes_new(["Gizi", "Tekanan Darah"], group="Skrining Gizi, Tekanan Darah", header=False),
    ))
    assert [(f["layanan"], f["parent_layanan"]) for f in _enumerate_forms(page)] == [
        ("Pemeriksaan Penyakit Kusta", "Layanan Penyakit Tropis Terabaikan"),
        ("Pemeriksaan Penyakit Frambusia", "Layanan Penyakit Tropis Terabaikan"),
        ("Skabies", "Layanan Penyakit Tropis Terabaikan"),
        ("Gizi", "Skrining Gizi, Tekanan Darah"),
        ("Tekanan Darah", "Skrining Gizi, Tekanan Darah"),
    ]


def test_click_input_data_hits_the_right_three_cell_row(page):
    page.set_content(_html(_MANDIRI, _nakes_new(["Kusta", "Skabies"])))
    assert _wait_input_data_button(page, "nakes", 1, timeout_ms=1000)
    assert _click_input_data(page, "nakes", 1)
    assert page.evaluate("() => window.__hit") == "Skabies"
    assert _click_input_data(page, "mandiri", 0)
    assert page.evaluate("() => window.__hit") == "demografi"
    assert not _flip_diperiksa_toggle(page, "nakes", 0)  # nothing to flip


def test_old_four_cell_rows_still_work(page):
    page.set_content(_html(_nakes_old("Kusta", checked=False), _nakes_old("Skabies", checked=True)))
    forms = _enumerate_forms(page)
    assert [(f["layanan"], f["needs_toggle"]) for f in forms] == [("Kusta", True), ("Skabies", False)]
    assert _flip_diperiksa_toggle(page, "nakes", 0)
    assert page.evaluate("() => window.__hit") == "toggle"
    assert _click_input_data(page, "nakes", 1)
    assert page.evaluate("() => window.__hit") == "Skabies"


def test_header_row_is_not_a_form(page):
    page.set_content(_html(_nakes_new([])))
    assert _enumerate_forms(page) == []


@pytest.mark.parametrize(("url", "expected"), [
    ("https://form.kemkes.go.id/api/proxy/kes-screening/asik/screening/asik/form-get-one", True),
    ("https://form.kemkes.go.id/api/cha/cha-formbuilder/v1/get/skrining-layanan", True),
    ("https://form.kemkes.go.id/api/cha/cha-formbuilder/v1/submit/pkg/skrining-layanan", False),
    ("https://form.kemkes.go.id/v2/skrining-form/abc", False),
])
def test_form_answer_fetch(url, expected):
    assert ssi.is_form_answer_fetch(url) is expected
