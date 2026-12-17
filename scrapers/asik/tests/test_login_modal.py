"""ASIK rejected-login dialog classifier (helpers/auth.py::_classify_login_modal).

Texts are the live dialogs read 2026-12-17 (fake account, captcha test).
Run:  cd scrapers/asik && ../../backend/.venv/bin/python -m pytest tests/test_login_modal.py
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from helpers.auth import _classify_login_modal  # noqa: E402


@pytest.mark.parametrize(("text", "kind", "wait"), [
    ("Belum berhasil masuk Email atau kata sandi Anda salah. Silahkan coba kembali Ok",
     "credentials", 0),
    ("Belum berhasil masuk Validasi Captcha gagal atau kedaluwarsa. Silahkan coba kembali Ok",
     "captcha", 0),
    ("perhatian Anda telah mencapai batas percobaan login. Silakan mencoba login kembali "
     "setelah 2 menit Ok", "locked", 125),
    ("Anda telah mencapai batas percobaan login. Silakan mencoba login kembali setelah 5 menit",
     "locked", 305),
    ("Anda telah mencapai batas percobaan login.", "locked", 125),
    ("Anda telah mencapai batas percobaan login, setelah 60 menit", "locked", 605),  # capped
    ("", "unknown", 0),
    ("Terjadi kesalahan server", "unknown", 0),
])
def test_classify(text, kind, wait):
    assert _classify_login_modal(text) == (kind, wait)
