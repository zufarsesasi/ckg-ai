"""ASIK ended the session mid-run (register.py `_wait_registration_page` + run()).

Live (BONANG I, 2026-12-22): a dead session still renders "Daftar Baru" for
~1 s, then the page gets 401s and logs itself out to /auth/login. register.py
clicked an instant-checked button and failed 4 of 32 probes with "could not
click 'Daftar Baru'". These pin: the button is waited for, a visible button is
not trusted without GET /me == 200, a session that ended BEFORE anything was
typed gets exactly one fresh login + retry, and one that ended later is never
re-run (the form may already hold the patient).

Fully offline: pages are fixtures served by Playwright routing.

Run:
    cd scrapers/asik_sync && ../../backend/.venv/bin/python -m pytest tests/test_session_ended.py
"""
import os
import sys
from types import SimpleNamespace

_SYNC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _SYNC_DIR)

import pytest
import register as R
from playwright.sync_api import sync_playwright

BASE = "https://asik.test"
_BUTTON = "<html><body><button>Daftar Baru</button></body></html>"
_LATE_BUTTON = (
    "<html><body><script>setTimeout(() => { const b = document.createElement('button');"
    " b.textContent = 'Daftar Baru'; document.body.appendChild(b); }, 1200)</script></body></html>"
)


@pytest.fixture
def page():
    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        pg = browser.new_page()
        yield pg
        browser.close()


def _serve(page, html):
    page.route(f"{BASE}/**", lambda route: route.fulfill(content_type="text/html", body=html))


def test_live_session_waits_for_a_late_button(page, monkeypatch):
    monkeypatch.setattr(R, "verify_session", lambda _ctx, _base: True)
    _serve(page, _LATE_BUTTON)
    page.goto(BASE + R.REGISTER_PATH)
    R._wait_registration_page(page, BASE)  # no raise: waited past the old ~3 s blind spot
    assert page.get_by_role("button", name="Daftar Baru").is_visible()


def test_visible_button_with_a_dead_session_is_session_ended(page, monkeypatch):
    monkeypatch.setattr(R, "verify_session", lambda _ctx, _base: False)
    _serve(page, _BUTTON)
    page.goto(BASE + R.REGISTER_PATH)
    with pytest.raises(R.AsikSessionEnded) as e:
        R._wait_registration_page(page, BASE)
    assert e.value.before_fill
    assert R.SESSION_ENDED_MSG in str(e.value)


def test_redirect_to_login_is_session_ended(page, monkeypatch):
    monkeypatch.setattr(R, "verify_session", lambda _ctx, _base: True)
    _serve(page, "<html><body><p>Masuk</p></body></html>")
    page.goto(BASE + "/auth/login")
    with pytest.raises(R.AsikSessionEnded) as e:
        R._wait_registration_page(page, BASE)
    assert e.value.before_fill


def test_button_that_never_shows_is_a_plain_error(page, monkeypatch):
    monkeypatch.setattr(R, "verify_session", lambda _ctx, _base: True)
    _serve(page, "<html><body><p>Memuat</p></body></html>")
    page.goto(BASE + R.REGISTER_PATH)
    with pytest.raises(RuntimeError) as e:
        R._wait_registration_page(page, BASE, timeout_ms=800)
    assert not isinstance(e.value, R.AsikSessionEnded)
    assert "Daftar Baru" in str(e.value)


# ── run(): one re-login, only before anything was typed ─────────────────────


def _run_with(monkeypatch, tmp_path, flows, calls):
    """run() with the browser and login faked; `flows` = what each
    _register_flow call does (an exception to raise or a result tuple).
    `calls` counts login / flow calls, readable even when run() raises."""
    page = SimpleNamespace(set_default_timeout=lambda _t: None, url=BASE)
    ctx = SimpleNamespace(pages=[page], close=lambda: None)
    monkeypatch.setattr(R, "_launch_persistent_with_retry", lambda *_a, **_k: ctx)
    monkeypatch.setattr(R, "restore_saved_auth_state", lambda *_a: None)
    monkeypatch.setattr(R, "save_auth_state", lambda *_a: None)
    monkeypatch.setattr(R, "_screenshot", lambda *_a: None)

    def fake_login(*_a, **_k):
        calls["login"] += 1
        return 0.0

    def fake_flow(*_a):
        step = flows[calls["flow"]]
        calls["flow"] += 1
        if isinstance(step, Exception):
            raise step
        return step

    monkeypatch.setattr(R, "login", fake_login)
    monkeypatch.setattr(R, "_register_flow", fake_flow)
    cfg = tmp_path / "c.json"
    cfg.write_text('{"register": {"nik": "3300000101800001"}, "headless": true}')
    return R.run(SimpleNamespace(config=str(cfg), output=None))


_OK = ("would_create", None, None, None, {})


def _calls():
    return {"login": 0, "flow": 0}


def test_session_ended_before_fill_logs_in_once_and_retries(monkeypatch, tmp_path):
    calls = _calls()
    res = _run_with(monkeypatch, tmp_path, [R.AsikSessionEnded("x", before_fill=True), _OK], calls)
    assert res["outcome"] == "would_create"
    assert calls == {"login": 2, "flow": 2}


def test_session_ended_twice_gives_up(monkeypatch, tmp_path):
    calls = _calls()
    with pytest.raises(R.AsikSessionEnded):
        _run_with(monkeypatch, tmp_path, [
            R.AsikSessionEnded("x", before_fill=True), R.AsikSessionEnded("y", before_fill=True),
        ], calls)
    assert calls == {"login": 2, "flow": 2}


def test_session_ended_after_typing_is_never_rerun(monkeypatch, tmp_path):
    calls = _calls()
    with pytest.raises(R.AsikSessionEnded):
        _run_with(monkeypatch, tmp_path, [R.AsikSessionEnded("logged out after Selanjutnya"), _OK],
                  calls)
    assert calls == {"login": 1, "flow": 1}
