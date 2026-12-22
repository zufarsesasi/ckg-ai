"""ASIK SSI API (helpers/ssi.py): the encrypted list / detail calls since 2026-12.

Offline: a fake page plays ASIK's server with its own key pair. `open_d` was
checked against live ASIK responses on 2026-12-22 (list + detail opened, the
ChaCha20-Poly1305 tag only verifies with the right key), `seal_d` by a live
detail-screening-ssi call answering 200. The detail fixture below is the key
shape printed from that live call (values are made up).

Run:  cd scrapers/asik && ../../backend/.venv/bin/python -m pytest tests/test_ssi.py
"""
import base64
import json
import os
import sys

import pytest
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import patient_scraper as P
from helpers import ssi
from helpers.auth import SessionExpiredError


def _point_b64(sk):
    return base64.b64encode(sk.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)).decode()


def _jwk_b64(sk):
    n = sk.private_numbers()
    u = lambda i: base64.urlsafe_b64encode(i.to_bytes(32, "big")).decode().rstrip("=")
    return base64.b64encode(json.dumps({"kty": "EC", "crv": "P-256", "d": u(n.private_value),
                                        "x": u(n.public_numbers.x), "y": u(n.public_numbers.y)}).encode()).decode()


class FakeAsik:
    """A page on ASIK: holds the ctk cookie and answers sealed POSTs."""

    def __init__(self, responder):
        self.server = ec.generate_private_key(ec.SECP256R1())
        self.client = ec.generate_private_key(ec.SECP256R1())
        ctk = base64.b64encode(json.dumps({"csk": _jwk_b64(self.client),
                                           "spk": _point_b64(self.server)}).encode()).decode()
        self.cookies_list = [{"name": "other", "value": "x"}, {"name": "asik_web_ctk", "value": ctk}]
        self.responder = responder
        self.requests = []
        self.context = self

    def cookies(self):
        return self.cookies_list

    def wait_for_timeout(self, _ms):
        pass

    def evaluate(self, js, arg=None):
        if "user_eksternal" in js:
            return {"user_id": "u1", "nik": "", "fullname": "", "faskes_code": "F1",
                    "partner_code": "", "partner_category_code": ""}
        if "crypto-key" in js:
            return 200
        body = json.loads(ssi.open_d(arg["d"], _jwk_b64(self.server)))
        self.requests.append((arg["path"], body))
        status, obj = self.responder(arg["path"], body, len(self.requests))
        if isinstance(obj, dict) and obj.get("_seal"):
            obj = {"_d": ssi.seal_d(json.dumps(obj["_seal"]), _point_b64(self.client))}
        return {"status": status, "text": json.dumps(obj)}


def test_seal_open_round_trip_and_wire_format():
    sk = ec.generate_private_key(ec.SECP256R1())
    d = ssi.seal_d('{"a":1}', _point_b64(sk))
    assert d[:5] == d[-6:-1] and d[-1].isdigit() and "=" not in d
    assert ssi.open_d(d, _jwk_b64(sk)) == '{"a":1}'
    with pytest.raises(InvalidTag):
        ssi.open_d(d, _jwk_b64(ec.generate_private_key(ec.SECP256R1())))


def test_session_keys_and_decode_body():
    page = FakeAsik(lambda *a: (200, {}))
    assert ssi.session_keys(page.context) is not None
    sealed = {"_d": ssi.seal_d('{"data": {"list": []}}', _point_b64(page.client))}
    assert ssi.decode_body(page.context, sealed) == {"data": {"list": []}}
    assert ssi.decode_body(page.context, {"data": [1]}) == {"data": [1]}  # plain: unchanged
    assert ssi.decode_body(page.context, {"_d": "garbage"}) is None      # unreadable ≠ empty
    page.cookies_list = []
    assert ssi.session_keys(page.context) is None
    assert ssi.decode_body(page.context, sealed) is None


def test_post_sends_user_and_payload_and_opens_reply():
    page = FakeAsik(lambda path, body, n: (200, {"_seal": {"statusCode": 200, "data": {"ok": True}}}))
    assert ssi.post(page, "/api/x", {"reg_id": "R1"}) == {"statusCode": 200, "data": {"ok": True}}
    path, body = page.requests[0]
    assert path == "/api/x" and body["reg_id"] == "R1" and body["user"]["faskes_code"] == "F1"


def test_post_errors():
    page = FakeAsik(lambda *a: (401, {"statusMessage": "Unauthorized"}))
    with pytest.raises(SessionExpiredError):
        ssi.post(page, "/api/x", {})
    page = FakeAsik(lambda *a: (403, {"statusMessage": "Forbidden"}))
    with pytest.raises(ssi.SsiError, match="403: Forbidden"):  # not a captcha re-login
        ssi.post(page, "/api/x", {})


def test_post_retries_once_on_encrypted_payload_required():
    def responder(path, body, n):
        if n == 1:
            return 400, {"data": {"code": "ENCRYPTED_PAYLOAD_REQUIRED"}}
        return 200, {"_seal": {"data": {"x": 1}}}
    page = FakeAsik(responder)
    assert ssi.post(page, "/api/x", {}) == {"data": {"x": 1}}
    assert len(page.requests) == 2


SSI_ROW = {"faskes_code": "F1", "faskes_name": "PKM", "is_report_available": False, "partner_code": "",
           "partner_name": "", "reg_id": "R1", "register_date": "2026-12-22", "ticket_number": "ABC-123",
           "screening_count_all": 8, "screening_count_done": 0, "self_check_status": "",
           "patient": {"age": "40", "birth_date": "1986-01-02", "fullname": "BUDI", "gender": "L",
                       "mobile_number": "08", "nik": "3321000000000001"},
           "treatment": {"attend_date": "2026-12-22", "done_date": None, "finished_date": None,
                         "register_date": "2026-12-22", "started_date": None}, "wali": None}


def test_list_page_payload_and_legacy_rows():
    page = FakeAsik(lambda *a: (200, {"_seal": {"statusCode": 200, "data": {
        "list": [SSI_ROW], "meta": {"limit": 10, "page": 1, "total_data": 1, "total_page": 1}}}}))
    rows, meta = ssi.list_page(page, tab_name="Sedang Pemeriksaan", date="2026-12-22")
    assert meta["total_page"] == 1
    assert rows == [{"reg_id": "R1", "ticket_number": "ABC-123", "register_date": "2026-12-22",
                     "screening_date": None, "patient_nik": "3321000000000001",
                     "patient_full_name": "BUDI", "patient_birth_date": "1986-01-02",
                     "faskes_code": "F1", "faskes_name": "PKM",
                     "screening_count_all": 8, "screening_count_done": 0}]
    _, body = page.requests[0]
    assert body["status"] == "layanan-mulai" and body["faskes_code"] == "F1"
    assert body["screening_start_date"] == body["screening_end_date"] == "2026-12-22"
    ssi.list_page(page, tab_name="Belum Pemeriksaan", date="2026-12-22", nik="3321000000000001")
    _, body = page.requests[1]
    assert body["status"] == "hadir" and body["patient_nik"] == "3321000000000001"
    assert body["screening_start_date"] == ""  # a NIK search has no date filter, as on the page


def test_local_date():
    assert ssi.local_date("2026-12-22") == "2026-12-22"
    assert ssi.local_date("2026-12-21T17:00:00Z") == "2026-12-22"        # UTC → WIB
    assert ssi.local_date("2026-12-22T08:30:00.123+07:00") == "2026-12-22"
    assert ssi.local_date("2026-12-22 08:30:00") == "2026-12-22"
    assert ssi.local_date("22-12-2026") is None
    assert ssi.local_date(None) is None


def test_list_page_refuses_unknown_shape():
    page = FakeAsik(lambda *a: (200, {"_seal": {"statusCode": 200, "data": {"rows": []}}}))
    with pytest.raises(ssi.SsiError, match="unrecognised"):
        ssi.list_page(page, tab_name="Belum Pemeriksaan", date="2026-12-22")


# Key shape of a live detail-screening-ssi `data` (2026-12-22); values invented.
SSI_DETAIL = {
    "reg_id": "R1", "faskes_code": "F1", "ticket_number": "ABC-123", "screening_date": "2026-12-22",
    "is_have_tatalaksana": False, "program_code": "pkg",
    "domicile": {"address": "JL. X", "province_name": "JAWA TENGAH", "city_name": "KAB. DEMAK",
                 "district_name": "BONANG", "sub_district_name": "BONANG", "rt": "1", "rw": "2",
                 "city_code": "", "district_code": "", "province_code": "", "sub_district_code": ""},
    "patient_detail": {"age": "40", "is_disability": False, "job": {"code": "J1", "text": "Petani"},
                       "marital_status": {"code": "M", "name": "Kawin"}, "patient_birth_date": "1986-01-02",
                       "patient_fullname": "BUDI SANTOSO ", "patient_gender": "L",
                       "patient_mobile_number": "081234", "patient_nik": "3321000000000001",
                       "wali_birth_date": "", "wali_fullname": "", "wali_gender": "",
                       "wali_mobile_number": "", "wali_nik": ""},
    "screening_forms": [
        {"form_code": "F-A", "form_link": "https://form.example/a", "form_name": "Mandiri A",
         "form_proses": "", "form_result": None, "is_skip": False, "is_submit_form": True,
         "layanan_optional": False, "layanan_sequence": 1, "submit_form_date": None},
        {"form_code": "F-B", "form_link": "https://form.example/b", "form_name": "Mandiri B",
         "form_proses": "", "form_result": None, "is_skip": False, "is_submit_form": False,
         "layanan_optional": False, "layanan_sequence": 2, "submit_form_date": None},
    ],
    "screening_layanan": [{"layanan": "Gizi", "layanan_code": "L1", "list_pemeriksaan": [
        {"pemeriksaan": "Antropometri", "pemeriksaan_code": "P1", "pemeriksaan_link": "https://form.example/p1",
         "is_skip": False, "is_submit_form": True},
        {"pemeriksaan": "Lingkar", "pemeriksaan_code": "P2", "pemeriksaan_link": "https://form.example/p2",
         "is_skip": False, "is_submit_form": False},
    ]}],
}


def test_normalize_detail_restores_old_names_like_asik():
    d = ssi.normalize_detail(SSI_DETAIL)
    f = d["screening_forms"][0]
    assert (f["FormLink"], f["FormName"], f["FormCode"], f["IsSubmitForm"]) == (
        "https://form.example/a", "Mandiri A", "F-A", True)
    assert d["screening_forms"][1]["IsSubmitForm"] is False
    assert [p["IsSubmitForm"] for p in d["screening_layanan"][0]["list_pemeriksaan"]] == [True, False]


def test_detail_formatter_reads_ssi_names():
    out = P._format_detail_data_from_api(ssi.normalize_detail(SSI_DETAIL))
    ind = out["data_individu"]
    assert ind["NIK"] == "3321000000000001" and ind["Nama"] == "BUDI SANTOSO"
    assert ind["Tanggal Lahir"] and ind["Nomor Tiket"] == "ABC-123" and ind["Pekerjaan"] == "Petani"
    assert ind["Nama Ibu/Wali"] == "-" and "data_wali" not in out
    assert out["data_domisili"]["Kecamatan"] == "BONANG"


def test_scrape_patient_opens_the_submitted_forms(monkeypatch):
    """The point of the mapping: with the SSI names, submitted forms must still
    be opened — unmapped, every patient would save with zero forms."""
    monkeypatch.setattr(P.ssi, "detail", lambda page, **kw: ssi.normalize_detail(SSI_DETAIL))
    opened = []

    def fake_batch(context, items, tab_pool=None):
        opened.extend(i["url"] for i in items)
        return [{"layanan": i["layanan"], "form_data": {"q": "a"}} for i in items]
    monkeypatch.setattr(P, "_batch_read_forms_via_tabs", fake_batch)
    page = FakeAsik(lambda *a: (200, {}))
    out = P.scrape_patient_via_api(page, faskes_code="F1", screening_date="2026-12-22",
                                   reg_id="R1", ticket_number="ABC-123")
    assert opened == ["https://form.example/a", "https://form.example/p1"]
    assert out["detail_data"]["data_individu"]["Nama"] == "BUDI SANTOSO"
    assert len(out["pemeriksaan_mandiri"]) == 1 and len(out["pelayanan_nakes"]) == 1


def test_detail_of_another_screening_date_is_refused(monkeypatch):
    monkeypatch.setattr(P.ssi, "detail", lambda page, **kw: ssi.normalize_detail(SSI_DETAIL))
    monkeypatch.setattr(P, "_batch_read_forms_via_tabs", lambda c, items, tab_pool=None: [])
    page = FakeAsik(lambda *a: (200, {}))
    with pytest.raises(ssi.ScreeningDateMismatch, match="2026-12-22 is not the requested 2026-12-21"):
        P.scrape_patient_via_api(page, faskes_code="F1", screening_date="2026-12-21", reg_id="R1",
                                 expect_date="2026-12-21", skip_forms=True)
    out = P.scrape_patient_via_api(page, faskes_code="F1", screening_date="2026-12-22", reg_id="R1",
                                   expect_date="2026-12-22", skip_forms=True)
    assert out["detail_data"]["data_individu"]["NIK"] == "3321000000000001"


def test_tatalaksana_unknown_shape_is_an_error_not_empty(monkeypatch):
    monkeypatch.setattr(P.ssi, "tatalaksana", lambda page, **kw: {"something": []})
    with pytest.raises(RuntimeError, match="unrecognised response shape"):
        P.scrape_patient_tatalaksana(FakeAsik(lambda *a: (200, {})), faskes_code="F1", reg_id="R1")
