"""A form row that is missing after a re-render (`_missing_row`).

BONANG I, 2026-12-23: 40 forms of 21 patients were `row_vanished` — almost all
rows we had no data for (ASIK drops Pemeriksaan Kadar CO after a "Tidak"
smoking answer). Each counted as failed, so 11 of 21 patients were never
stamped and every cron run re-synced them. One Tekanan Darah row — which we
did have data for — vanished because the list was read while ASIK was still
re-rendering it. Offline: static HTML in headless Chromium, no ASIK.

Run:  cd scrapers/asik_sync && ../../backend/.venv/bin/python -m pytest tests/test_row_vanished.py
"""
import os
import sys
import time

_SYNC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _SYNC_DIR)
sys.path.insert(0, os.path.join(os.path.dirname(_SYNC_DIR), "asik"))

import pytest
from playwright.sync_api import sync_playwright
from sync import _missing_row, _slugify_form

_TD = "Tekanan Darah Dewasa Lansia"
_CO = "Pemeriksaan Kadar CO (Hanya Diisi Apabila Merokok atau Terpapar Asap Rokok)"
_GROUP = "Skrining Faktor Risiko"


def _row(name):
    return (
        f'<div class="w-full grid grid-cols-5 py-4"><div class="col-span-2">{name}</div>'
        f'<div class="text-center">Belum Pemeriksaan</div>'
        f'<div class="flex"><button class="btn-outline-primary">'
        f'<div><div>Input Data</div></div></button></div></div>'
    )


def _page_html(names, late=None, late_ms=0):
    """The accordion with `names`; `late` is appended by the page itself after
    `late_ms`, the way ASIK's list fills in after a re-render."""
    script = ""
    if late:
        script = (
            "<script>setTimeout(() => document.getElementById('rows')"
            f".insertAdjacentHTML('beforeend', {_row(late)!r}), {late_ms});</script>"
        )
    return (
        f"<html><body><div><button>{_GROUP}</button><div>"
        f"<div id=\"rows\" class=\"space-y-2\">{''.join(_row(n) for n in names)}</div>"
        f"</div></div>{script}</body></html>"
    )


def _target(name):
    return {"kind": "nakes", "layanan": name, "parent_layanan": _GROUP, "occurrence": 0}


_OURS = {_slugify_form(_TD): [{"field": "Sistole", "value": "120"}]}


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


def test_a_gone_row_we_have_no_data_for_is_a_skip_and_costs_no_wait(page):
    page.set_content(_page_html([_TD]))
    t0 = time.monotonic()
    row, _rows, rec = _missing_row(page, _target(_CO), [], _OURS)
    assert time.monotonic() - t0 < 0.5
    assert row is None
    assert rec["status"] == "skipped_no_section"  # counted as skipped, not failed
    assert rec["error"] is None


def test_a_row_with_our_data_that_is_still_loading_is_found(page):
    page.set_content(_page_html([_CO], late=_TD, late_ms=1200))
    row, rows, rec = _missing_row(page, _target(_TD), [], _OURS)
    assert rec is None
    assert row["layanan"] == _TD
    assert [r["layanan"] for r in rows] == [_CO, _TD]  # the caller works on the fresh list


def test_a_row_with_our_data_that_stays_gone_fails_with_ids_only(page):
    page.set_content(_page_html([_CO]))
    row, _rows, rec = _missing_row(page, _target(_TD), [], _OURS, settle_ms=1200)
    assert row is None
    assert rec["status"] == "row_vanished"  # failed → retried next run
    assert "1 rows after 1 s" in rec["error"]


def test_the_parent_label_counts_as_our_data_too(page):
    page.set_content(_page_html([_CO]))
    ours = {_slugify_form(_GROUP): [{"field": "x", "value": "1"}]}
    _, _, rec = _missing_row(page, _target(_TD), [], ours, settle_ms=600)
    assert rec["status"] == "row_vanished"
