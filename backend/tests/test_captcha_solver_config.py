"""ASIK login captcha config the worker hands to the scraper (_build_captcha_solver).

Default is the local solver (SVM + ddddocr fallback): no llm_config is read.
"llm" keeps the old path as an escape hatch.
"""
from pathlib import Path

import pytest

from app.config import settings
from app.tasks import scrape as scrape_mod


def test_default_is_local_and_never_reads_llm_config(monkeypatch):
    assert settings.ASIK_CAPTCHA_SOLVER == "local"
    monkeypatch.setattr(settings, "ASIK_CAPTCHA_MODEL_PATH", None)

    def _boom(db):
        pytest.fail("local captcha must not read llm_config")

    monkeypatch.setattr(scrape_mod.llm_config_crud, "get_active_for_captcha", _boom)
    cfg = scrape_mod._build_captcha_solver(db=None)
    assert cfg == {
        "type": "local",
        "model_path": str(scrape_mod.SCRAPERS_ROOT.parent / "captcha-solver" / "models" / "model_1000.pkl"),
        "min_confidence": 0.7,
    }
    assert "api_key" not in cfg and "llm_config_id" not in cfg


def test_default_model_path_points_at_repo_captcha_solver(monkeypatch):
    monkeypatch.setattr(settings, "ASIK_CAPTCHA_MODEL_PATH", None)
    p = Path(scrape_mod._build_captcha_solver(db=None)["model_path"])
    assert p.parent == scrape_mod.SCRAPERS_ROOT.parent / "captcha-solver" / "models"


def test_model_path_override(monkeypatch):
    monkeypatch.setattr(settings, "ASIK_CAPTCHA_MODEL_PATH", "/models/v2.pkl")
    assert scrape_mod._build_captcha_solver(db=None)["model_path"] == "/models/v2.pkl"


def test_llm_mode_keeps_old_path(monkeypatch):
    monkeypatch.setattr(settings, "ASIK_CAPTCHA_SOLVER", "llm")
    monkeypatch.setattr(scrape_mod.llm_config_crud, "get_active_for_captcha", lambda db: None)
    assert scrape_mod._build_captcha_solver(db=None) == {"type": "manual", "api_key": ""}
