"""register-pre precheck (register.py `precheck`): the body the step-1 form
sends, and what we keep of ASIK's answer.

Shapes as seen live 2026-12-23 (BONANG I, 8 patients whose register outcome
was known): ALREADY_SCREENED carries alert_detail {examining_health_centre,
fullname, screening_date "YYYY-MM-DD", service_name}; INVALID_DATA and VALID
carry none. The name ASIK echoes back must never leave the runner.

Run:  cd scrapers/asik_sync && ../../backend/.venv/bin/python -m pytest tests/test_precheck.py
"""
import os
import sys

_SYNC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _SYNC_DIR)
sys.path.insert(0, os.path.join(os.path.dirname(_SYNC_DIR), "asik"))

from register import _precheck_payload, _precheck_result

_ITEM = {
    "key": "p1", "nik": "3321010101800001", "nama": "Uji Coba", "dob": "1980-01-01",
    "gender": "Perempuan", "whatsapp": "81234567890", "exam_date": "2026-12-23",
}


def test_payload_is_what_the_step1_form_sends():
    assert _precheck_payload(_ITEM) == {
        "nik": "3321010101800001", "fullname": "Uji Coba", "birth_date": "1980-01-01",
        "gender": "PEREMPUAN", "phone_number": "6281234567890",
        "screening_date": "2026-12-23", "wali": None,
    }
    assert _precheck_payload({**_ITEM, "gender": "Laki-laki"})["gender"] == "LAKI-LAKI"


def test_already_screened_keeps_where_when_what_but_not_the_name():
    res = {"statusCode": 200, "data": {
        "is_valid": False, "validation_code": "ALREADY_SCREENED",
        "reason": "Individu sudah menerima layanan", "detail": {"nik": "x", "fullname": "Uji Coba"},
        "alert_detail": {"examining_health_centre": "BONANG I", "fullname": "Uji Coba",
                         "screening_date": "2026-08-10", "service_name": "CKG Umum"},
    }}
    out = _precheck_result(res)
    assert out == {"code": "ALREADY_SCREENED", "is_valid": False, "served": {
        "tempat": "BONANG I", "tanggal": "2026-08-10", "layanan": "CKG Umum"}}
    assert "Uji Coba" not in repr(out)


def test_invalid_and_valid_carry_no_served_detail():
    for code, valid in (("INVALID_DATA", False), ("VALID", True)):
        out = _precheck_result({"data": {"is_valid": valid, "validation_code": code,
                                         "alert_detail": None, "detail": None}})
        assert out == {"code": code, "is_valid": valid, "served": None}


def test_odd_answers_never_raise():
    assert _precheck_result({}) == {"code": None, "is_valid": None, "served": None}
    assert _precheck_result({"data": "x"})["code"] is None
    out = _precheck_result({"data": {"validation_code": "ALREADY_SCREENED",
                                     "alert_detail": {"examining_health_centre": " ", "screening_date": 5}}})
    assert out["served"] == {}
