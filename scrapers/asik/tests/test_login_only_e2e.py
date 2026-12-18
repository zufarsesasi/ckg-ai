"""End-to-end: the real ``scraper.py --login-only`` against a FAKE ASIK on
127.0.0.1 (tests/fake_asik.py). Never contacts the real ASIK: the scraper runs
with ASIK_LOCAL_ONLY=1, which refuses a non-loopback base_url and aborts (and
prints) any non-loopback browser request; the test asserts none was printed.

Captchas are real ASIK samples from captcha-solver/datasets/images.zip (label =
file name), pre-filtered to those the local SVM reads correctly, so the solver
under test is the production one (type "local") and the submit count is
deterministic.

Run:  cd scrapers/asik && ../../backend/.venv/bin/python -m pytest tests/test_login_only_e2e.py
"""
import json
import os
import subprocess
import sys
import zipfile
from pathlib import Path

import pytest

ASIK_DIR = Path(__file__).resolve().parents[1]
REPO = ASIK_DIR.parents[1]
ZIP = REPO / "captcha-solver" / "datasets" / "images.zip"
MODEL = REPO / "captcha-solver" / "models" / "model_1000.pkl"
sys.path.insert(0, str(ASIK_DIR))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from fake_asik import FakeAsik

EMAIL = "petugas@puskesmas.test"
PASSWORD = "benar-123"

pytestmark = pytest.mark.skipif(
    not (ZIP.is_file() and MODEL.is_file()),
    reason="captcha dataset or model_1000.pkl not present here",
)


@pytest.fixture(scope="module")
def captchas(tmp_path_factory):
    """A few real captchas the production SVM answers confidently AND right."""
    import captcha_local as L

    model, reason = L.load_svm(MODEL)
    assert model is not None, reason
    d = tmp_path_factory.mktemp("cap")
    out = []
    with zipfile.ZipFile(ZIP) as z:
        for n in sorted(n for n in z.namelist() if n[:4].isdigit() and n.endswith(".jpg")):
            p = Path(z.extract(n, d))
            answer, conf = L.svm_predict(model, p)
            if answer == p.name[:4] and conf >= 0.7:
                out.append((p.name[:4], p.read_bytes(), "image/jpeg"))
            if len(out) == 3:
                break
    assert out, "no dataset captcha the SVM reads confidently"
    return out


def _run(fake: FakeAsik, tmp: Path, password: str) -> tuple[int, str, Path]:
    session_dir = tmp / "session"
    for sub in ("session", "shots", "out"):
        (tmp / sub).mkdir()
    cfg = {
        "base_url": fake.base_url,
        "form_origin": fake.base_url,  # never the real form.kemkes.go.id
        "login_path": "/login",
        "timeout": 20000,
        "credentials": {"username": EMAIL, "password": password},
        "captcha_solver": {"type": "local", "model_path": str(MODEL), "min_confidence": 0.7},
    }
    (tmp / "config.json").write_text(json.dumps(cfg))
    env = {
        "PYTHONUNBUFFERED": "1",
        "ASIK_LOCAL_ONLY": "1",
        "SCRAPER_CONFIG": str(tmp / "config.json"),
        "SCRAPER_SESSION_DIR": str(session_dir),
        "SCRAPER_SCREENSHOT_DIR": str(tmp / "shots"),
        "SCRAPER_OUTPUT_DIR": str(tmp / "out"),
    }
    for k in ("PATH", "HOME", "LANG", "PLAYWRIGHT_BROWSERS_PATH", "TMPDIR"):
        if os.environ.get(k):
            env[k] = os.environ[k]
    p = subprocess.run(
        [sys.executable, "-u", "scraper.py", "--login-only", "--headless"],
        cwd=ASIK_DIR, env=env, capture_output=True, text=True, timeout=120, check=False,
    )
    out = p.stdout + p.stderr
    assert PASSWORD not in out and "salah-456" not in out  # never logs the password
    return p.returncode, out, session_dir


def _lines(out: str) -> list[str]:
    return [ln.strip() for ln in out.splitlines()]


def test_correct_credential_logs_in_and_saves_session(captchas, tmp_path):
    with FakeAsik(EMAIL, PASSWORD, captchas) as fake:
        code, out, session_dir = _run(fake, tmp_path, PASSWORD)
    assert code == 0, out
    assert "ASIK_LOGIN_OK" in _lines(out), out
    assert "ASIK_LOGIN_EXHAUSTED" not in _lines(out)
    assert fake.submits == [(True, True)], fake.submits
    state = json.loads((session_dir / "playwright_state.json").read_text())
    assert any(c["name"] == "sess" and c["value"] == "ok" for c in state["cookies"])
    assert (session_dir / "web_storage.json").is_file()
    # Nothing past login: no pelayanan scraping calls, only login + session probe.
    assert not [p for p in fake.paths if p.startswith("POST") and p != "POST /api/login"]
    assert "ASIK_BLOCKED_REQUEST" not in out  # no request ever aimed off 127.0.0.1


def test_wrong_password_stops_after_exactly_one_submit(captchas, tmp_path):
    with FakeAsik(EMAIL, PASSWORD, captchas) as fake:
        code, out, session_dir = _run(fake, tmp_path, "salah-456")
    assert code != 0
    lines = _lines(out)
    assert "ASIK_LOGIN_WRONG_CREDENTIALS" in lines, out
    assert "ASIK_LOGIN_EXHAUSTED" in lines
    assert "ASIK_LOGIN_OK" not in lines
    assert any(ln.startswith("ASIK_LOGIN_MODAL: ") and "kata sandi Anda salah" in ln for ln in lines)
    assert fake.submits == [(True, False)], fake.submits  # exactly ONE submit
    assert not (session_dir / "playwright_state.json").exists()
    assert "ASIK_BLOCKED_REQUEST" not in out


def test_local_only_guard_refuses_a_real_host(tmp_path):
    """The guard the two tests above rely on: a non-loopback base_url is
    refused before the browser navigates anywhere."""
    for sub in ("session", "shots", "out"):
        (tmp_path / sub).mkdir()
    (tmp_path / "config.json").write_text(json.dumps({
        "base_url": "https://asik.invalid", "credentials": {"username": "a", "password": "b"},
        "captcha_solver": {"type": "local", "model_path": str(MODEL)},
    }))
    env = {k: os.environ[k] for k in ("PATH", "HOME", "PLAYWRIGHT_BROWSERS_PATH") if k in os.environ}
    env.update({
        "ASIK_LOCAL_ONLY": "1", "SCRAPER_CONFIG": str(tmp_path / "config.json"),
        "SCRAPER_SESSION_DIR": str(tmp_path / "session"),
        "SCRAPER_SCREENSHOT_DIR": str(tmp_path / "shots"),
        "SCRAPER_OUTPUT_DIR": str(tmp_path / "out"),
    })
    p = subprocess.run(
        [sys.executable, "-u", "scraper.py", "--login-only", "--headless"],
        cwd=ASIK_DIR, env=env, capture_output=True, text=True, timeout=60, check=False,
    )
    assert p.returncode != 0
    assert "ASIK_LOCAL_ONLY: refusing non-local base_url" in p.stdout + p.stderr
