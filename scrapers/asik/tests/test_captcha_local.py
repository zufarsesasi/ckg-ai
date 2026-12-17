"""Tests for the local ASIK captcha solver (captcha_local.py). Offline: no ASIK.

* preprocessing is byte-identical to captcha-solver/models/seg2.py (the
  model was trained on it — any drift silently wrecks accuracy)
* confidence gate, ddddocr fallback, "no solver at all" error
* a model pickled by another scikit-learn version is refused
* data-URL decoding used by the login loop

Run:  cd scrapers/asik && ../../backend/.venv/bin/python -m pytest tests/test_captcha_local.py
"""
import base64
import importlib
import os
import pickle
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest

ASIK_DIR = Path(__file__).resolve().parents[1]
REPO = ASIK_DIR.parents[1]
SOLVER_DIR = REPO / "captcha-solver"
ZIP = SOLVER_DIR / "datasets" / "images.zip"
MODEL = SOLVER_DIR / "models" / "model_1000.pkl"
sys.path.insert(0, str(ASIK_DIR))

import captcha_local as L  # noqa: E402


@pytest.fixture(autouse=True)
def _fresh_caches():
    L._svm_cache.clear()
    L._warned.clear()
    yield
    L._svm_cache.clear()


@pytest.fixture(scope="module")
def dataset(tmp_path_factory):
    if not ZIP.is_file():
        pytest.skip("captcha-solver/datasets/images.zip not present")
    d = tmp_path_factory.mktemp("captcha")
    with zipfile.ZipFile(ZIP) as z:
        names = sorted(n for n in z.namelist() if n[:4].isdigit())
        # every 25th image: both JPG (API originals) and PNG (old screenshots)
        pick = names[::25] + [n for n in names if n.endswith(".png")][:5]
        for n in pick:
            z.extract(n, d)
    return sorted(p for p in d.rglob("*.*") if p.is_file())


def _seg2():
    old = sys.argv
    sys.argv = ["x", os.devnull]  # seg2 globs argv[1] on import
    sys.path.insert(0, str(SOLVER_DIR / "models"))
    try:
        return importlib.import_module("seg2")
    finally:
        sys.argv = old
        sys.path.remove(str(SOLVER_DIR / "models"))


def test_preprocessing_matches_training_seg2(dataset):
    seg2 = _seg2()
    for p in dataset:
        ours = L.crops(p)
        theirs, _forced = seg2.crops(str(p))
        assert len(ours) == len(theirs) == 4, p.name
        for a, b in zip(ours, theirs, strict=True):
            assert np.array_equal(a, b), p.name
            assert np.array_equal(L.feat(a), seg2.feat(b)), p.name


@pytest.mark.skipif(not MODEL.is_file(), reason="model_1000.pkl not mounted here")
def test_real_model_reads_dataset(dataset):
    model, reason = L.load_svm(MODEL)
    assert model is not None, reason
    right = sum(L.svm_predict(model, p)[0] == p.name[:4] for p in dataset)
    assert right >= 0.9 * len(dataset)


def test_real_ddddocr_agreement_is_precise(dataset):
    pytest.importorskip("ddddocr")
    answered = [(L.ddddocr_agree(p), p.name[:4]) for p in dataset]
    answered = [(a, lab) for a, lab in answered if a]
    assert answered, "ddddocr never agreed — decoding broken?"
    assert sum(a == lab for a, lab in answered) >= 0.85 * len(answered)


class _FakeModel:
    pass


def test_confident_svm_answer_is_used(monkeypatch):
    monkeypatch.setattr(L, "load_svm", lambda p: (_FakeModel(), ""))
    monkeypatch.setattr(L, "svm_predict", lambda m, p: ("1234", 0.91))
    monkeypatch.setattr(L, "ddddocr_agree", lambda p: pytest.fail("no fallback when SVM works"))
    assert L.solve_local("x.jpg", {"model_path": "m", "min_confidence": 0.7}) == "1234"


def test_unsure_svm_asks_for_new_captcha_without_ddddocr(monkeypatch):
    monkeypatch.setattr(L, "load_svm", lambda p: (_FakeModel(), ""))
    monkeypatch.setattr(L, "svm_predict", lambda m, p: ("1234", 0.69))
    monkeypatch.setattr(L, "ddddocr_agree", lambda p: pytest.fail("unsure SVM must not consult ddddocr"))
    assert L.solve_local("x.jpg", {"model_path": "m", "min_confidence": 0.7}) == ""


def test_default_threshold_is_0_7(monkeypatch):
    monkeypatch.setattr(L, "load_svm", lambda p: (_FakeModel(), ""))
    monkeypatch.setattr(L, "svm_predict", lambda m, p: ("1234", 0.69))
    assert L.solve_local("x.jpg", {"model_path": "m"}) == ""


def test_missing_model_falls_back_to_ddddocr(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(L, "ddddocr_agree", lambda p: "5678")
    cfg = {"model_path": str(tmp_path / "nope.pkl")}
    assert L.solve_local("x.jpg", cfg) == "5678"
    assert L.solve_local("x.jpg", cfg) == "5678"
    out = capsys.readouterr().out
    assert out.count("fallback ddddocr") == 1  # warned once per run, not per attempt


def test_no_solver_at_all_raises_instead_of_burning_attempts(monkeypatch, tmp_path):
    def _no_ddddocr(p):
        raise ImportError("ddddocr")

    monkeypatch.setattr(L, "ddddocr_agree", _no_ddddocr)
    with pytest.raises(L.CaptchaSolverUnavailable):
        L.solve_local("x.jpg", {"model_path": str(tmp_path / "nope.pkl")})


def _tiny_svc():
    import warnings

    from sklearn.svm import SVC

    X = np.array([[0.0], [0.1], [0.2], [1.0], [1.1], [1.2]] * 3)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", FutureWarning)  # same SVC(probability=True) as train.py
        return SVC(probability=True, random_state=0).fit(X, ["0", "0", "0", "1", "1", "1"] * 3)


def _captcha_shaped_svc():
    """Tiny SVC on real-sized (2,080) captcha features, passes the self-check."""
    import warnings

    from sklearn.svm import SVC

    rng = np.random.default_rng(0)
    X = np.vstack([L.feat(rng.random((28, 28), dtype=np.float32) * 255) for _ in range(12)])
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", FutureWarning)
        return SVC(probability=True, random_state=0).fit(X, ["0", "1"] * 6)


def test_model_from_other_sklearn_version_is_refused(tmp_path):
    import sklearn

    raw = pickle.dumps(_tiny_svc())
    cur = sklearn.__version__.encode()
    assert cur in raw
    fake = b"9" * len(cur)  # same length keeps the pickle framing valid
    p = tmp_path / "old.pkl"
    p.write_bytes(raw.replace(cur, fake))
    model, reason = L.load_svm(p)
    assert model is None
    assert "scikit-learn lain" in reason


def test_model_from_same_version_loads(tmp_path):
    p = tmp_path / "ok.pkl"
    p.write_bytes(pickle.dumps(_captcha_shaped_svc()))
    model, reason = L.load_svm(p)
    assert model is not None, reason


def test_not_a_classifier_is_refused(tmp_path):
    p = tmp_path / "junk.pkl"
    p.write_bytes(pickle.dumps({"a": 1}))
    assert L.load_svm(p)[0] is None


def test_save_captcha_src_decodes_data_url(tmp_path):
    from helpers.auth import _save_captcha_src

    data = b"\xff\xd8\xff\xe0fakejpeg"
    src = "data:image/jpeg;base64," + base64.b64encode(data).decode()
    p = _save_captcha_src(src, tmp_path / "captcha_attempt_1")
    assert p == tmp_path / "captcha_attempt_1.jpg"
    assert p.read_bytes() == data


@pytest.mark.parametrize("src", ["", "https://x/captcha.jpg", "data:text/plain;base64,aGk=",
                                 "data:image/jpeg,notbase64", "data:image/jpeg;base64,"])
def test_save_captcha_src_rejects_non_image_data_urls(tmp_path, src):
    from helpers.auth import _save_captcha_src

    assert _save_captcha_src(src, tmp_path / "c") is None


def test_model_with_wrong_feature_count_is_refused_at_load(tmp_path):
    # _tiny_svc expects 1 feature; real captcha features are 2,080. Must fail
    # the load-time self-check (→ ddddocr), not return "" on every attempt.
    p = tmp_path / "wrongdim.pkl"
    p.write_bytes(pickle.dumps(_tiny_svc()))
    model, reason = L.load_svm(p)
    assert model is None
    assert "self-check" in reason


def test_broken_svm_falls_back_instead_of_refreshing_forever(monkeypatch, tmp_path):
    p = tmp_path / "wrongdim.pkl"
    p.write_bytes(pickle.dumps(_tiny_svc()))
    monkeypatch.setattr(L, "ddddocr_agree", lambda path: "4321")
    assert L.solve_local("x.jpg", {"model_path": str(p)}) == "4321"


def test_unreadable_image_only_skips_that_captcha(monkeypatch, tmp_path):
    monkeypatch.setattr(L, "load_svm", lambda p: (_FakeModel(), ""))
    bad = tmp_path / "bad.jpg"
    bad.write_bytes(b"not an image")
    monkeypatch.setattr(L, "svm_predict", lambda m, path: (_ for _ in ()).throw(L.ImageUnreadable("x")))
    assert L.solve_local(str(bad), {"model_path": "m"}) == ""


def test_svm_runtime_error_is_not_swallowed(monkeypatch):
    # A systematic failure must surface (run fails, no EXHAUSTED marker), not
    # silently burn all 20 attempts.
    monkeypatch.setattr(L, "load_svm", lambda p: (_FakeModel(), ""))
    monkeypatch.setattr(L, "svm_predict", lambda m, path: (_ for _ in ()).throw(RuntimeError("boom")))
    with pytest.raises(RuntimeError):
        L.solve_local("x.jpg", {"model_path": "m"})


def test_sklearn_pinned_exactly_in_backend_pyproject():
    import re

    import sklearn

    text = (REPO / "backend" / "pyproject.toml").read_text()
    m = re.search(r'"scikit-learn==([^"]+)"', text)
    assert m, "scikit-learn must be pinned with == (the SVM pickle is version-bound)"
    assert m.group(1) == sklearn.__version__
