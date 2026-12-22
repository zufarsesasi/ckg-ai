"""A tab whose badge says N > 0 but whose list API returned no rows must FAIL the
scrape, not pass as "empty" (scraper.py `_check_list_readable`).

Live case (BONANG I, 2026-12-22): ASIK moved the Pelayanan list to an encoded
`/api/pkg/ssi/list-kunjungan-umum` response; list-claim stopped firing, every
tab read 0 rows while "Belum Pemeriksaan" showed 31, and the job said success.

Run:  cd scrapers/asik && ../../backend/.venv/bin/python -m pytest tests/test_list_unreadable.py
"""
import os
import sys
from types import SimpleNamespace

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import scraper as S


def test_badge_with_rows_missing_raises():
    with pytest.raises(RuntimeError, match=S.LIST_UNREADABLE_MARKER):
        S._check_list_readable("Belum Pemeriksaan", 31)


@pytest.mark.parametrize("badge", [0, None])
def test_genuinely_empty_or_unknown_badge_passes(badge):
    S._check_list_readable("Selesai Pemeriksaan", badge)


def _scraper(badge, monkeypatch, rows):
    monkeypatch.setattr(S.ssi, "page_user", lambda page: {})
    monkeypatch.setattr(S.ssi, "list_page", lambda page, **kw: (rows, {"total_page": 0}))
    s = S.CKGPelayananScraper.__new__(S.CKGPelayananScraper)
    s.args = SimpleNamespace(max_pages=None)
    s.config = {}
    s.date = "2026-12-22"
    s._tab_badge = badge
    return s


def test_deep_scrape_fails_when_badge_contradicts_empty_list(monkeypatch):
    with pytest.raises(RuntimeError, match="badge shows 31"):
        _scraper(31, monkeypatch, [])._deep_scrape_patients(None, "Belum Pemeriksaan", "belum_pemeriksaan", 4)


def test_deep_scrape_empty_tab_with_zero_badge_returns_nothing(monkeypatch):
    assert _scraper(0, monkeypatch, [])._deep_scrape_patients(None, "Selesai Pemeriksaan", "selesai_pemeriksaan") == []


def test_deep_scrape_aborts_on_a_patient_of_another_date(monkeypatch):
    """List rows carry no screening date (register_date is the registration day,
    seen live: a 22 Dec list held rows registered on the 21st — must NOT abort);
    the detail's date is checked, and a mismatch aborts the whole scrape."""
    rows = [{"reg_id": "R1", "register_date": "2026-12-21", "screening_date": None, "patient_nik": "1"}]
    seen = {}

    def fake_detail(page, **kw):
        seen.update(kw)
        raise S.ssi.ScreeningDateMismatch("reg_id R1: screening date 2026-12-20 is not the requested 2026-12-22")
    monkeypatch.setattr(S, "scrape_patient_via_api", fake_detail)
    s = _scraper(1, monkeypatch, rows)
    s.niks, s.mandiri_only = set(), False
    s._save_progress = lambda *a: None
    with pytest.raises(RuntimeError, match="Date filter mismatch"):
        s._deep_scrape_patients(SimpleNamespace(context=None), "Belum Pemeriksaan", "belum_pemeriksaan")
    assert seen["expect_date"] == "2026-12-22"
