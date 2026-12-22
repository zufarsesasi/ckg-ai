"""Regression tests for the registration commit (register.py `_commit_registration`).

Live change (BONANG I, 2026-12-22): ASIK's form now has TWO steps. Step 2 ends
with "Kembali" + "Daftarkan", which commits; the old step 3 ("Selanjutnya" →
List Data Individu → Pilih → "Daftarkan dengan NIK") is gone. register.py kept
looking for "Selanjutnya" and every live create failed. These pin: the 2-step
form commits via the exact, enabled "Daftarkan"; a disabled one or a lookalike
("Daftarkan dengan NIK", "Daftar Baru") is never clicked; the old form still
takes the old path.

Fully offline: the form is a string fixture in headless Chromium.

Run:
    cd scrapers/asik_sync && ../../backend/.venv/bin/python -m pytest tests/test_commit_registration.py
"""
import os
import sys

_SYNC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _SYNC_DIR)

import pytest
import register as R
from playwright.sync_api import sync_playwright

_SUCCESS = (
    "<script>function ok(){ window.__clicks = (window.__clicks||0) + 1;"
    " document.getElementById('modal').innerHTML ="
    " '<p>Berhasil Daftar</p><p>No. Tiket: JTN-QAD</p><button onclick=\"this.parentNode.innerHTML=\\'\\'\">Tutup</button>'; }"
    "</script>"
)


def _step2(buttons):
    return (
        "<html><body><button>Daftar Baru</button>"
        "<p>Isi data pendukung</p>"
        f"<div>{buttons}</div><div id='modal'></div>{_SUCCESS}</body></html>"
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


def _clicks(page):
    return page.evaluate("() => window.__clicks || 0")


def test_two_step_form_commits_via_daftarkan(page):
    page.set_content(_step2("<button>Kembali</button><button onclick='ok()'>Daftarkan</button>"))
    assert R._commit_registration(page, "3321000000000001") == "JTN-QAD"
    assert _clicks(page) == 1
    assert page.inner_text("#modal") == ""  # Tutup closed the modal


def test_styled_div_button_commits(page):
    page.set_content(_step2(
        "<div style='cursor:pointer'>Kembali</div>"
        "<div style='cursor:pointer' onclick='ok()'>Daftarkan</div>"
    ))
    assert R._commit_registration(page, "3321000000000001") == "JTN-QAD"


def test_disabled_daftarkan_is_not_clicked(page):
    page.set_content(_step2(
        "<button>Kembali</button><button disabled onclick='ok()'>Daftarkan</button>"
    ))
    with pytest.raises(RuntimeError, match="'Daftarkan' not clickable"):
        R._commit_registration(page, "3321000000000001")
    assert _clicks(page) == 0


def test_not_allowed_cursor_daftarkan_is_not_clicked(page):
    page.set_content(_step2(
        "<div style='cursor:not-allowed' onclick='ok()'>Daftarkan</div>"
    ))
    with pytest.raises(RuntimeError, match="'Daftarkan' not clickable"):
        R._commit_registration(page, "3321000000000001")
    assert _clicks(page) == 0


def test_lookalike_buttons_are_never_clicked(page):
    page.set_content(_step2("<button onclick='ok()'>Daftarkan dengan NIK</button>"))
    with pytest.raises(RuntimeError, match="'Daftarkan' not clickable"):
        R._commit_registration(page, "3321000000000001")
    assert _clicks(page) == 0


def test_no_confirmation_raises(page):
    page.set_content(_step2("<button>Daftarkan</button>"))
    R_wait = R._wait_for_text
    R._wait_for_text = lambda page, needles, timeout_ms=0: R_wait(page, needles, timeout_ms=500)
    try:
        with pytest.raises(RuntimeError, match="no 'Berhasil Daftar' confirmation"):
            R._commit_registration(page, "3321000000000001")
    finally:
        R._wait_for_text = R_wait


def test_old_three_step_form_keeps_the_old_path(page, monkeypatch):
    calls = []
    monkeypatch.setattr(R, "_step3_select_and_commit", lambda pg, nik: calls.append(nik) or "OLD-1")
    page.set_content(_step2(
        "<div style='cursor:pointer'>Selanjutnya</div><button onclick='ok()'>Daftarkan</button>"
    ))
    assert R._commit_registration(page, "3321000000000001") == "OLD-1"
    assert calls == ["3321000000000001"]
    assert _clicks(page) == 0
