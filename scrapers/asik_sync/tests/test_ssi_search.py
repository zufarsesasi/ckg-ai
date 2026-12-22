"""NIK-search verification on ASIK's encrypted list (since 2026-12).

The NIK box now fires `POST /api/pkg/ssi/list-kunjungan-umum` with a sealed
`{"_d": …}` body, and selecting the NIK filter first refetches the UNFILTERED
list — seen live 2026-12-22: a 10-row response, then the 1-row search. The
check must read the sealed rows, wait for the filtered one, and never read a
body it cannot open as "empty tab". Offline.

Run:  cd scrapers/asik_sync && ../../backend/.venv/bin/python -m pytest tests/test_ssi_search.py
"""
import base64
import json
import os
import sys

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

_SYNC_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, _SYNC_DIR)
sys.path.insert(0, os.path.dirname(_SYNC_DIR))
sys.path.insert(0, os.path.join(os.path.dirname(_SYNC_DIR), "asik"))

from helpers import ssi
from sync import _extract_search_rows, _wait_search_rows

NIK = "3321000000000001"
URL = "https://asik.invalid/api/pkg/ssi/list-kunjungan-umum"


def _row(nik, date="2026-12-22"):
    return {"reg_id": "R-" + nik[-3:], "register_date": date, "ticket_number": "T",
            "patient": {"nik": nik, "fullname": "X"}, "treatment": {}}


class Page:
    def __init__(self):
        self.sk = ec.generate_private_key(ec.SECP256R1())
        n = self.sk.private_numbers()
        u = lambda i: base64.urlsafe_b64encode(i.to_bytes(32, "big")).decode().rstrip("=")
        csk = base64.b64encode(json.dumps({"kty": "EC", "crv": "P-256", "d": u(n.private_value),
                                           "x": u(n.public_numbers.x), "y": u(n.public_numbers.y)}).encode()).decode()
        ctk = base64.b64encode(json.dumps({"csk": csk, "spk": "unused"}).encode()).decode()
        self._cookies = [{"name": "asik_web_ctk", "value": ctk}]
        self.context = self
        self.later = []        # responses that "arrive" while we wait
        self.interceptor = None

    def cookies(self):
        return self._cookies

    def sealed(self, rows):
        point = base64.b64encode(self.sk.public_key().public_bytes(
            serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)).decode()
        body = json.dumps({"statusCode": 200, "data": {"list": rows, "meta": {"total_data": len(rows)}}})
        return {"url": URL, "status": 200, "body": {"_d": ssi.seal_d(body, point)}}

    def wait_for_timeout(self, _ms):
        if self.later:
            self.interceptor.all_responses.append(self.later.pop(0))


class Interceptor:
    def __init__(self, entries):
        self.all_responses = list(entries)


def test_extract_reads_the_ssi_row_shape():
    assert _extract_search_rows({"data": {"list": [_row(NIK)]}}) == [
        {"nik": NIK, "screening_date": "2026-12-22", "name": "X"}]


def test_visit_day_prefers_check_in_in_wib_over_registration():
    row = _row(NIK, date="2026-12-21")
    row["treatment"] = {"attend_date": "2026-12-21T17:30:00Z"}  # 22 Dec 00:30 WIB
    assert _extract_search_rows({"data": {"list": [row]}})[0]["screening_date"] == "2026-12-22"


def test_waits_past_the_unfiltered_list_for_the_search():
    page = Page()
    unfiltered = page.sealed([_row("3321000000000999"), _row(NIK)])
    page.interceptor = Interceptor([unfiltered])
    page.later = [page.sealed([_row(NIK)])]
    rows = _wait_search_rows(page, page.interceptor, 0, nik=NIK)
    assert [r["nik"] for r in rows] == [NIK]


def test_unfiltered_list_only_is_returned_at_timeout_as_foreign():
    page = Page()
    page.interceptor = Interceptor([page.sealed([_row("3321000000000999")])])
    rows = _wait_search_rows(page, page.interceptor, 0, timeout_ms=300, nik=NIK)
    assert [r["nik"] for r in rows] == ["3321000000000999"]  # caller: "filter not applied"


def test_empty_tab_is_empty():
    page = Page()
    page.interceptor = Interceptor([page.sealed([])])
    assert _wait_search_rows(page, page.interceptor, 0, nik=NIK) == []


def test_unopenable_body_is_cannot_verify_not_empty():
    page = Page()
    page.interceptor = Interceptor([{"url": URL, "status": 200, "body": {"_d": "abcde" + "A" * 40 + "abcde0"}}])
    assert _wait_search_rows(page, page.interceptor, 0, timeout_ms=300, nik=NIK) is None
    page._cookies = []  # no key at all
    page.interceptor = Interceptor([page.sealed([_row(NIK)])])
    assert _wait_search_rows(page, page.interceptor, 0, timeout_ms=300, nik=NIK) is None
