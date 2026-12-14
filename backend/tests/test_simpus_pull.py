"""SIMPUS source: HTTP client, credential-kind mapping, API URL validation.

The DB upsert/delete mirror (app.tasks.simpus.store_visits) needs Postgres
(ON CONFLICT) and was verified end-to-end against a local SIDAK-BE.
"""

import base64
from datetime import date
from types import SimpleNamespace
from unittest.mock import MagicMock

import httpx
import pytest
from pydantic import TypeAdapter, ValidationError

from app.config import settings
from app.crud import puskesmas as crud
from app.integrations.simpus import SimpusError, _chunks, fetch_ckg_visits
from app.schemas.puskesmas import ApiUrl, CredIn


def test_chunks_respect_31_day_cap():
    assert _chunks(date(2026, 1, 1), date(2026, 1, 31)) == [(date(2026, 1, 1), date(2026, 1, 31))]
    assert _chunks(date(2026, 1, 1), date(2026, 2, 1)) == [
        (date(2026, 1, 1), date(2026, 1, 31)),
        (date(2026, 2, 1), date(2026, 2, 1)),
    ]


def test_fetch_sends_basic_x_authorization_and_merges_chunks():
    seen = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen.append(req)
        a = req.url.params["tanggal_awal"]
        return httpx.Response(200, json={"error": False, "data": [{"id_kunjungan": a}]})

    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        out = fetch_ckg_visits("https://h/simpus-api/", "u", "t:k", date(2026, 1, 1), date(2026, 2, 5), client=c)

    assert [i["id_kunjungan"] for i in out] == ["2026-01-01", "2026-02-01"]
    assert seen[0].url.path == "/simpus-api/ckgpull/kunjungan"
    assert seen[0].headers["X-Authorization"] == "Basic " + base64.b64encode(b"u:t:k").decode()
    assert seen[0].url.params["tanggal_akhir"] == "2026-01-31"


@pytest.mark.parametrize("status,body", [
    (401, {"error": True, "message": "Access denied"}),
    (500, None),
    # Wrong API prefix: SIDAK-BE replies 200 with a different body. Must raise,
    # never read as "0 visits" (that would wipe the mirror window).
    (200, {"error_message": "Page not found : Project x was not found"}),
    (200, {"error": False}),
])
def test_fetch_raises_on_error(status, body):
    def handler(_req):
        return httpx.Response(status, json=body) if body else httpx.Response(status, text="boom")

    with httpx.Client(transport=httpx.MockTransport(handler)) as c, pytest.raises(SimpusError):
        fetch_ckg_visits("https://h/api", "u", "t", date(2026, 1, 1), date(2026, 1, 1), client=c)


def test_simpus_cred_never_lands_in_asik_column():
    obj = SimpleNamespace(epus_cred=None, asik_cred=None, simpus_cred=None)
    crud.set_cred(MagicMock(), obj, "simpus", CredIn(email="u", password="t"))
    assert obj.simpus_cred is not None and obj.asik_cred is None and obj.epus_cred is None
    assert crud.get_cred_decrypted(obj, "simpus") == {"email": "u", "password": "t"}
    crud.clear_cred(MagicMock(), obj, "simpus")
    assert obj.simpus_cred is None


def test_api_url_validation(monkeypatch):
    ta = TypeAdapter(ApiUrl)
    assert ta.validate_python("https://simpus.example.id/simpus-api/") == "https://simpus.example.id/simpus-api"
    with pytest.raises(ValidationError):
        ta.validate_python("simpus.example.id")  # no scheme
    with pytest.raises(ValidationError):
        ta.validate_python("https://h.id/api?x=1")
    monkeypatch.setattr(settings, "APP_ENV", "local")
    assert ta.validate_python("https://sidak.test/api") == "https://sidak.test/api"
    monkeypatch.setattr(settings, "APP_ENV", "production")
    with pytest.raises(ValidationError):
        ta.validate_python("https://sidak.test/api")
    with pytest.raises(ValidationError):
        ta.validate_python("http://simpus.example.id/simpus-api")  # cleartext in prod
    with pytest.raises(ValidationError):
        ta.validate_python("https://169.254.169.254/latest")
