"""Regression tests for the registration exam-date calendar (register.py).

Live bug (BONANG I, 2026-12-22): ASIK marks TODAY with an empty dot span before
the day number. `_scan_exam_buttons` read span[0] as the day, so today's button
was skipped, and the nearest-day fallback booked every same-day visit on the
next day. These pin: today is found, and no day other than the requested one
is ever clicked (missing / greyed day, or calendar on the wrong month → raise).

Fully offline: the calendar is a string fixture in headless Chromium.

Run:
    cd scrapers/asik_sync && ../../backend/.venv/bin/python -m pytest tests/test_exam_calendar.py
"""
import os
import sys

_SYNC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _SYNC_DIR)

import pytest
import register as R
from playwright.sync_api import sync_playwright


def _day(day, quota, *, today=False, disabled=False):
    dot = '<span class="dot"></span>' if today else ""
    dis = " disabled" if disabled else ""
    return (f'<button class="day" data-day="{day}"{dis}>{dot}'
            f"<span>{day}</span><span>{quota}</span></button>")


def _calendar(month="Des", year="2026", days=""):
    return (
        "<html><body><div>"
        f'<button style="width:40px">{month}</button><button style="width:50px">{year}</button>'
        '<button class="nav">&lt;</button><button class="nav">&gt;</button>'
        f"</div><div>{days}</div>"
        '<div id="picked"></div>'
        "<script>document.querySelectorAll('button.day').forEach(b => b.addEventListener("
        "'click', () => { document.getElementById('picked').textContent = b.dataset.day; }));"
        "</script></body></html>"
    )


_DEC = "".join(
    [_day(d, 0) for d in range(1, 22)]
    + [_day(22, 500, today=True)]
    + [_day(d, 500) for d in range(23, 32)]
    + [_day(1, 0, disabled=True), _day(2, 0, disabled=True)]  # greyed January spill-over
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


def _picked(page):
    return page.evaluate("() => document.getElementById('picked').textContent")


def test_scan_finds_today_behind_its_dot(page):
    page.set_content(_calendar(days=_DEC))
    days = {(c["day"], c["quota"]) for c in R._scan_exam_buttons(page) if not c["disabled"]}
    assert (22, 500) in days
    assert (21, 0) in days and (23, 500) in days


def test_click_today_books_today(page):
    page.set_content(_calendar(days=_DEC))
    pick = R._click_exam_day(page, 22)
    assert pick["day"] == 22
    assert _picked(page) == "22"


def test_quota_zero_day_is_still_booked_exactly(page):
    page.set_content(_calendar(days=_DEC))
    R._click_exam_day(page, 18)
    assert _picked(page) == "18"


def test_enabled_day_wins_over_greyed_spill_over_with_same_number(page):
    page.set_content(_calendar(days=_DEC))
    R._click_exam_day(page, 1)
    assert _picked(page) == "1"
    assert page.locator("button.day").nth(0).get_attribute("data-day") == "1"


def test_greyed_requested_day_raises_and_clicks_nothing(page):
    days = _day(21, 0) + _day(22, 500, disabled=True) + _day(23, 500)
    page.set_content(_calendar(days=days))
    with pytest.raises(RuntimeError, match="exam day 22 is disabled"):
        R._click_exam_day(page, 22)
    assert _picked(page) == ""


def test_missing_requested_day_raises_and_clicks_nothing(page):
    page.set_content(_calendar(days=_day(21, 0) + _day(23, 500)))
    with pytest.raises(RuntimeError, match="exam day 22 is not shown"):
        R._click_exam_day(page, 22)
    assert _picked(page) == ""


def test_calendar_stuck_on_another_month_raises_and_clicks_nothing(page):
    # Header says November and the arrows do nothing: day 22 here is the wrong month.
    page.set_content(_calendar(month="Nov", days=_DEC))
    with pytest.raises(RuntimeError, match="did not reach 2026-12"):
        R._pick_exam_date(page, "2026-12-22")
    assert _picked(page) == ""


def test_pick_exam_date_on_target_month(page):
    page.set_content(_calendar(days=_DEC))
    assert R._pick_exam_date(page, "2026-12-22")["day"] == 22
    assert _picked(page) == "22"
