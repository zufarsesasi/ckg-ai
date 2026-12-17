"""
Local ASIK captcha solver (no network, no LLM)
==============================================
Solver type ``"local"`` in ``captcha_solver.py``. Order:

1. **SVM** trained in ``captcha-solver/`` (file ``config["model_path"]``,
   mounted at deploy, not in git). Answer only when the least certain digit
   scores >= ``min_confidence`` (default 0.7: cross-validated on 1,000
   captchas it answers 92.6% of them, 97.6% correct). Below that → ``""``, and
   the login loop refreshes the captcha without submitting.
2. **ddddocr**, only when the SVM can't be used (file missing, unreadable, or
   pickled by another scikit-learn version): answer only when the standard
   and beta models agree on 4 digits (answers ~53%, ~96% correct).

Neither usable → :class:`CaptchaSolverUnavailable`. The login fails WITHOUT
printing ``ASIK_LOGIN_EXHAUSTED``, so a broken install never trips the ASIK
login breaker the way 20 wrong submits would.

Image segmentation + features MUST stay byte-identical to
``captcha-solver/models/seg2.py`` (the model was trained on them);
``tests/test_captcha_local.py`` pins that.
"""

import pickle
import warnings
from pathlib import Path

MIN_CONFIDENCE_DEFAULT = 0.7

_THR = 50  # seg2.py default threshold


class CaptchaSolverUnavailable(RuntimeError):
    """Neither the SVM model nor ddddocr can run in this environment."""


class ImageUnreadable(ValueError):
    """The captcha file could not be decoded as an image."""


# ── seg2.py, verbatim logic (training-time preprocessing) ────────────────────

def _runs(col):
    r = []
    s = None
    for i, c in enumerate(list(col) + [0]):
        if c > 0 and s is None:
            s = i
        if c == 0 and s is not None:
            r.append([s, i])
            s = None
    return r


def _segment(m):
    import numpy as np

    col = m.sum(0)
    r = [x for x in _runs(col) if col[x[0]:x[1]].sum() > 15]
    while len(r) > 4:
        ink = [col[a:b].sum() for a, b in r]
        i = int(np.argmin(ink))
        if ink[i] < 0.3 * np.median(ink):
            del r[i]
            continue
        gaps = [r[i + 1][0] - r[i][1] for i in range(len(r) - 1)]
        i = int(np.argmin(gaps))
        r[i] = [r[i][0], r[i + 1][1]]
        del r[i + 1]
    while len(r) < 4:
        i = int(np.argmax([b - a for a, b in r]))
        a, b = r[i]
        lo, hi = a + (b - a) // 4, b - (b - a) // 4
        cut = lo + int(np.argmin(col[lo:hi])) if hi > lo else (a + b) // 2
        r[i:i + 1] = [[a, cut], [cut, b]]
    return r


def _crop(g, m, a, b):
    import cv2
    import numpy as np

    sub = m[:, a:b]
    ys = np.where(sub.sum(1) > 0)[0]
    y0, y1 = (ys[0], ys[-1] + 1) if len(ys) else (0, 50)
    c = g[max(0, y0 - 2):y1 + 2, max(0, a - 2):b + 2].astype(np.float32)
    h, w = c.shape
    s = max(h, w)
    pad = np.zeros((s, s), np.float32)
    pad[(s - h) // 2:(s - h) // 2 + h, (s - w) // 2:(s - w) // 2 + w] = c
    return cv2.resize(pad, (28, 28))


def crops(path):
    """The 4 digit crops (28×28 float32) of a captcha image file."""
    import cv2
    import numpy as np

    im = cv2.imread(str(path))
    if im is None:
        raise ImageUnreadable(f"cannot read image {path}")
    g = 255 - cv2.medianBlur(im.min(axis=2), 3)
    m = cv2.morphologyEx(
        (g > _THR).astype(np.uint8), cv2.MORPH_OPEN, np.ones((2, 2), np.uint8)
    )
    return [_crop(g, m, a, b) for a, b in _segment(m)]


def feat(c):
    import numpy as np
    from skimage.feature import hog

    return np.concatenate([
        hog(c, orientations=9, pixels_per_cell=(4, 4), cells_per_block=(2, 2)),
        c.ravel() / 255 * 0.3,
    ])


# ── SVM ──────────────────────────────────────────────────────────────────────

_svm_cache: dict = {}  # model_path -> (model | None, reason)


def load_svm(model_path):
    """(model, "") or (None, reason). Loaded once per process per path."""
    key = str(model_path or "")
    if key in _svm_cache:
        return _svm_cache[key]
    result = _load_svm_uncached(model_path)
    _svm_cache[key] = result
    return result


def _load_svm_uncached(model_path):
    if not model_path:
        return None, "model_path tidak diisi"
    p = Path(model_path)
    if not p.is_file():
        return None, f"file model tidak ada: {p}"
    try:
        import sklearn
        from sklearn.exceptions import InconsistentVersionWarning
    except Exception as exc:  # noqa: BLE001 — any import failure = unusable
        return None, f"scikit-learn tidak bisa di-import: {type(exc).__name__}"
    try:
        with warnings.catch_warnings():
            # A pickle from another scikit-learn version may load yet predict
            # wrongly — refuse it rather than submit garbage.
            warnings.simplefilter("error", InconsistentVersionWarning)
            with open(p, "rb") as f:
                model = pickle.load(f)  # trusted: our own model, mounted read-only
    except InconsistentVersionWarning as exc:
        return None, (
            f"model dibuat dengan scikit-learn lain (terpasang {sklearn.__version__}): {exc}"
        )
    except Exception as exc:  # noqa: BLE001
        return None, f"model tidak bisa dibuka: {type(exc).__name__}"
    if not hasattr(model, "predict_proba") or not hasattr(model, "classes_"):
        return None, "file model bukan classifier scikit-learn"
    # Self-check once: the lazily imported image stack (numpy / OpenCV /
    # scikit-image) and the model's feature count must work together. A failure
    # here would otherwise make EVERY captcha return "" → 20 refreshes →
    # ASIK_LOGIN_EXHAUSTED → breaker pause, for an install problem.
    try:
        import cv2  # noqa: F401
        import numpy as np

        model.predict_proba([feat(np.zeros((28, 28), np.float32))])
    except Exception as exc:  # noqa: BLE001
        return None, f"model gagal self-check: {type(exc).__name__}: {exc}"[:300]
    return model, ""


def svm_predict(model, image_path):
    """(answer, confidence). Confidence = probability of the least sure digit."""
    probs = model.predict_proba([feat(c) for c in crops(image_path)])
    answer = "".join(str(x) for x in model.classes_[probs.argmax(1)])
    return answer, float(probs.max(1).min())


# ── ddddocr fallback ─────────────────────────────────────────────────────────

_ddd: list = []  # [standard, beta] once loaded


def _ddddocr_models():
    if not _ddd:
        import ddddocr

        _ddd.extend([ddddocr.DdddOcr(show_ad=False), ddddocr.DdddOcr(show_ad=False, beta=True)])
    return _ddd


def _digits_only(ocr, data: bytes) -> str:
    """Greedy CTC decode restricted to digits: a step whose overall argmax is
    the blank stays blank; otherwise emit that step's most likely digit."""
    import numpy as np

    r = ocr.classification(data, probability=True)
    cs = r["charset"]
    probs = np.array(r["probabilities"]).reshape(len(r["probabilities"]), -1)
    didx = [i for i, c in enumerate(cs) if c != "" and c in "0123456789"]
    out, prev = "", None
    for row in probs:
        c = "" if cs[int(row.argmax())] == "" else cs[didx[int(row[didx].argmax())]]
        if c != prev and c != "":
            out += c
        prev = c
    return out


def ddddocr_agree(image_path) -> str:
    """4 digits when both ddddocr models agree, else ""."""
    data = Path(image_path).read_bytes()
    std, beta = _ddddocr_models()
    a, b = _digits_only(std, data), _digits_only(beta, data)
    return b if a == b and len(b) == 4 and b.isdigit() else ""


# ── entry point ──────────────────────────────────────────────────────────────

_warned: set = set()


def solve_local(image_path, solver_cfg: dict) -> str:
    """Answer the captcha, or "" to ask for a fresh one without submitting."""
    model, reason = load_svm(solver_cfg.get("model_path"))
    if model is not None:
        thr = float(solver_cfg.get("min_confidence", MIN_CONFIDENCE_DEFAULT))
        try:
            answer, conf = svm_predict(model, image_path)
        except ImageUnreadable:
            # One undecodable image ≠ broken solver (the stack passed its
            # self-check in load_svm): ask for a fresh captcha.
            print("CAPTCHA_LOCAL: gambar captcha tidak bisa dibaca, minta captcha baru", flush=True)
            return ""
        if conf >= thr:
            print(f"CAPTCHA_LOCAL: svm conf={conf:.2f}", flush=True)
            return answer
        print(f"CAPTCHA_LOCAL: svm ragu conf={conf:.2f} < {thr}, minta captcha baru", flush=True)
        return ""

    if reason not in _warned:
        _warned.add(reason)
        print(f"CAPTCHA_LOCAL: SVM tidak dipakai ({reason}); fallback ddddocr", flush=True)
    try:
        answer = ddddocr_agree(image_path)
    except ImportError as exc:
        raise CaptchaSolverUnavailable(
            f"SVM tidak tersedia ({reason}) dan ddddocr tidak terpasang"
        ) from exc
    print(
        "CAPTCHA_LOCAL: ddddocr " + ("sepakat" if answer else "tidak sepakat, minta captcha baru"),
        flush=True,
    )
    return answer
