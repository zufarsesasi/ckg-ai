"""Out-of-bounds SIMPUS values are never default-filled (decided 2026-12-17).

`_fill_required_defaults` skips every required question whose normalized label
is in `no_default`, so the pre-Kirim coverage check holds that form back
instead of sending a made-up measurement. Fully offline — page calls stubbed.

Run: cd scrapers/asik_sync && ../../backend/.venv/bin/python -m pytest tests/
"""
import os
import sys

_SYNC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _SYNC_DIR)
sys.path.insert(0, os.path.dirname(_SYNC_DIR))
sys.path.insert(0, os.path.join(os.path.dirname(_SYNC_DIR), "asik"))

import sync

QUESTIONS = [
    {"dataName": "bb", "label": "Berat Badan (Kg) *", "kind": "number"},
    {"dataName": "tb", "label": "Pengukuran Tinggi Badan (cm)", "kind": "number"},
]


class _Page:
    def wait_for_timeout(self, _ms):
        pass


def _run(monkeypatch, no_default):
    filled = []
    monkeypatch.setattr(sync, "_unfilled_required_questions",
                        lambda _p: [q for q in QUESTIONS if q["dataName"] not in filled])
    monkeypatch.setattr(sync, "_fill_number",
                        lambda _p, name, _v: filled.append(name) or True)
    defaults = {
        sync._normalize_default_label("Berat Badan (Kg)"): {"value": 60, "kind": "number"},
        sync._normalize_default_label("Pengukuran Tinggi Badan (cm)"): {"value": 160, "kind": "number"},
    }
    recorded = sync._fill_required_defaults(_Page(), defaults, no_default=no_default)
    return filled, recorded


def test_held_label_is_never_default_filled(monkeypatch):
    held = frozenset({sync._normalize_default_label("Berat Badan (Kg)")})
    filled, recorded = _run(monkeypatch, held)
    assert filled == ["tb"]
    assert [r["value"] for r in recorded] == [160]


def test_without_holds_both_are_filled(monkeypatch):
    filled, _ = _run(monkeypatch, frozenset())
    assert filled == ["bb", "tb"]


def test_config_key_reaches_every_form():
    # main() reads the key and threads it into each _process_form call.
    import inspect
    src = inspect.getsource(sync)
    assert 'no_default = frozenset(cfg.get("no_default_fields") or [])' in src
    assert "no_default=no_default," in src
    assert "_fill_required_defaults(page, default_values, no_default=no_default)" in src



def test_nothing_outside_the_backend_map_is_ever_defaulted():
    # Since 2026-12-22 only the backend's two allowed questions may be defaulted:
    # no live "safe option", no "-" for text, no number guess for anything else.
    for q in (
        {"label": "Apakah Anda merokok?", "kind": "radio", "options": ["Ya", "Tidak"]},
        {"label": "Jenis pemeriksaan", "kind": "dropdown", "options": ["Normal", "Abnormal"]},
        {"label": "Keterangan", "kind": "text"},
        {"label": "Berapa menit per hari?", "kind": "number"},
        {"label": "Hasil Pemeriksaan Kreatinin", "kind": "number"},
    ):
        assert sync._resolve_default(q, {}) is None, q
    allowed = {sync._normalize_default_label("Apakah Anda penyandang disabilitas?"):
               {"value": "Non disabilitas", "kind": "radio"}}
    q = {"label": "Apakah Anda penyandang disabilitas? *", "kind": "radio", "options": ["Disabilitas", "Non disabilitas"]}
    assert sync._resolve_default(q, allowed) == "Non disabilitas"
