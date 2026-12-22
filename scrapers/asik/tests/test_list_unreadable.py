"""A tab whose badge says N > 0 but whose list API yielded no rows must FAIL the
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


def _scraper(badge, records):
    s = S.CKGPelayananScraper.__new__(S.CKGPelayananScraper)
    s.args = SimpleNamespace(max_pages=None)
    s.config = {}
    s.base_url = "https://asik.invalid"
    s._tab_badge = badge
    s._records_from_list_claim = lambda page: records
    return s


def test_deep_scrape_fails_when_badge_contradicts_empty_list(monkeypatch):
    monkeypatch.setattr(S, "get_mitra_token", lambda ctx, url: "x" * 30)
    page = SimpleNamespace(context=None)
    with pytest.raises(RuntimeError, match="badge shows 31"):
        _scraper(31, [])._deep_scrape_patients(page, "Belum Pemeriksaan", "belum_pemeriksaan", 4)


def test_deep_scrape_empty_tab_with_zero_badge_returns_nothing(monkeypatch):
    monkeypatch.setattr(S, "get_mitra_token", lambda ctx, url: "x" * 30)
    page = SimpleNamespace(context=None)
    assert _scraper(0, [])._deep_scrape_patients(page, "Selesai Pemeriksaan", "selesai_pemeriksaan") == []
