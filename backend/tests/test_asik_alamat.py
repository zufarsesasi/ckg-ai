"""ASIK default alamat from the SIMPUS wilayah (Round 2).

- the resolver rules (app/services/asik_alamat_resolver.py) against a scripted
  teritorial-service (fetch_locations patched — nothing reaches ASIK);
- the shared HTTP client + the /asik-locations proxy (httpx MockTransport);
- lenient `wilayah` claim parsing and the SSO side (stored on change, autofill
  enqueued only while the alamat is empty);
- the asik_alamat.autofill task (saves only a full match, never overwrites);
- GET / PUT /me/puskesmas/alamat-default (shapes, audit, admin tokens 403).
The ``*_db`` tests repeat the write paths against a real, migrated Postgres
(rolled-back transaction) and self-skip when none is reachable.
"""

import json
import uuid
from datetime import UTC, datetime
from types import SimpleNamespace

import httpx
import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

# The SSO test harness (key pair, fake DB / Redis, enqueue recorder).
from test_simpus_sso import (
    SIMPUS_PK,
    _mint,
    _post,
    client,  # noqa: F401  (fixture)
    db,  # noqa: F401  (fixture)
    enqueued,  # noqa: F401  (fixture)
    key_file,  # noqa: F401  (fixture)
    pk_id,  # noqa: F401  (fixture)
    rate_limited,  # noqa: F401  (fixture)
    redis,  # noqa: F401  (fixture)
)

from app.api import deps
from app.api.deps import get_db
from app.api.routes import auth as auth_route
from app.api.routes import me as me_route
from app.core.security import create_access_token
from app.core.simpus_sso import _opt_wilayah_claim
from app.crud import puskesmas as puskesmas_crud
from app.integrations import asik_teritorial
from app.integrations.asik_teritorial import TeritorialUnavailable, fetch_locations
from app.main import app
from app.models.puskesmas import Puskesmas
from app.services import asik_alamat_resolver as resolver
from app.services.asik_alamat_resolver import normalize_name, resolve
from app.tasks import asik_alamat as autofill_mod

# Captured before the autouse `enqueued` fixture (imported below) patches it.
_REAL_ENQUEUE = auth_route._enqueue_alamat_autofill

# ─────────────────────────── scripted teritorial-service ──────────────────────

# level → [(name, code, parent_code)] — ASIK spelling, Kemendagri codes.
TERITORIAL = {
    "province": [("Jawa Barat", "32", None), ("Jawa Tengah", "33", None)],
    "city": [("Kab. Demak", "3321", "33"), ("Kota Semarang", "3374", "33")],
    "district": [
        ("Mranggen", "332101", "3321"),
        ("Karangawen", "332102", "3321"),
        ("Sayung", "332103", "3321"),
        ("Sayung", "332199", "3321"),  # ambiguous name within the kota
    ],
    "subdistrict": [
        ("Banyumeneng", "3321012001", "332101"),
        ("Kebonbatur", "3321012002", "332101"),
    ],
}


class ScriptedTeritorial:
    """Stand-in for list_locations (the Redis index): every child of the
    parent whose name contains `search`. Records every call."""

    def __init__(self, fail: bool = False):
        self.calls: list[tuple[str, str, str | None]] = []
        self.fail = fail

    def __call__(self, level, search="", parent_code=None):
        self.calls.append((level, search, parent_code))
        if self.fail:
            raise TeritorialUnavailable("down")
        return [
            (name, code) for name, code, parent in TERITORIAL[level]
            if (level == "province" or parent == parent_code)
            and search.lower() in name.lower()
        ]


@pytest.fixture
def asik(monkeypatch):
    scripted = ScriptedTeritorial()
    monkeypatch.setattr(resolver, "list_locations", scripted)
    return scripted


def _w(prov=("33", "JAWA TENGAH"), kab=("3321", "KABUPATEN DEMAK"),
       kec=("332101", "MRANGGEN"), kel=None):
    def lv(t):
        return None if t is None else {"kode": t[0], "nama": t[1]}
    return {"provinsi": lv(prov), "kabupaten": lv(kab), "kecamatan": lv(kec), "kelurahan": lv(kel)}


def _codes(levels):
    return [lv.code for lv in levels]


# ───────────────────────────────── resolver ───────────────────────────────────


@pytest.mark.parametrize("a,b", [
    ("KABUPATEN DEMAK", "Kab. Demak"),
    ("KAB DEMAK", "Demak"),
    ("KECAMATAN  MRANGGEN ", "Mranggen"),
    ("KOTA SEMARANG", "Semarang"),
    ("DESA BANYU-MENENG", "Kelurahan Banyu Meneng"),
])
def test_normalize_name(a, b):
    assert normalize_name(a) == normalize_name(b)


def test_full_match_returns_asik_names_and_codes(asik):
    levels = resolve(_w(kel=("3321012001", "DESA BANYUMENENG")))
    assert [(lv.name, lv.code) for lv in levels] == [
        ("Jawa Tengah", "33"), ("Kab. Demak", "3321"), ("Mranggen", "332101"),
        ("Banyumeneng", "3321012001"),
    ]
    # Whole child lists from the index, never a name search against ASIK.
    assert asik.calls == [
        ("province", "", None), ("city", "", "33"), ("district", "", "3321"),
        ("subdistrict", "", "332101"),
    ]


def test_bps_7_digit_kecamatan_matches_by_name(asik):
    levels = resolve(_w(kec=("3321010", "KECAMATAN MRANGGEN")))
    assert _codes(levels) == ["33", "3321", "332101"]


def test_6_digit_kecamatan_code_mismatch_falls_back_to_name(asik):
    assert _codes(resolve(_w(kec=("332150", "Karangawen")))) == ["33", "3321", "332102"]


def test_ambiguous_kecamatan_name_stops(asik):
    levels = resolve(_w(kec=("3321030", "SAYUNG"), kel=("3321030001", "X")))
    assert _codes(levels) == ["33", "3321"]
    assert not any(c[0] == "subdistrict" for c in asik.calls)


def test_empty_kelurahan_gives_three_levels(asik):
    assert _codes(resolve(_w(kel=None))) == ["33", "3321", "332101"]


def test_kelurahan_by_name_when_code_differs(asik):
    levels = resolve(_w(kel=("3321010001", "KELURAHAN KEBONBATUR")))
    assert _codes(levels)[-1] == "3321012002"


def test_kota_code_must_match_exactly(asik):
    # Name finds "Kab. Demak" but the code is another kota → stop at provinsi.
    assert _codes(resolve(_w(kab=("3399", "DEMAK")))) == ["33"]


def test_unknown_provinsi_resolves_nothing(asik):
    assert resolve(_w(prov=("99", "ANTAH"))) == []


def test_null_nama_matches_by_code_only(asik):
    # Provinsi + kota by code alone; a BPS kecamatan without a name stops.
    assert _codes(resolve(_w(prov=("33", None), kab=("3321", None), kec=("3321010", None)))) == [
        "33", "3321",
    ]
    # The index holds every child of the parent, so a nameless Kemendagri
    # kecamatan / kelurahan code is matched too.
    assert _codes(resolve(_w(kab=("3321", None), kec=("332101", None)))) == [
        "33", "3321", "332101",
    ]
    assert _codes(resolve(_w(kel=("3321012001", None)))) == [
        "33", "3321", "332101", "3321012001",
    ]


def test_resolver_never_searches_asik_live(asik, monkeypatch):
    # The live one-page search (fetch_locations) must not be used by the
    # resolver: SSO autofill and the jadwal page's saran read the index.
    assert not hasattr(resolver, "fetch_locations")
    resolve(_w(kel=("3321012001", "BANYUMENENG")))
    assert all(search == "" for _lvl, search, _parent in asik.calls)


@pytest.mark.parametrize("wilayah", [None, {}, {"provinsi": None}, "x"])
def test_no_wilayah_resolves_nothing(asik, wilayah):
    assert resolve(wilayah) == []


def test_resolver_propagates_teritorial_errors(monkeypatch):
    monkeypatch.setattr(resolver, "list_locations", ScriptedTeritorial(fail=True))
    with pytest.raises(TeritorialUnavailable):
        resolve(_w())


# ───────────────────── shared HTTP client + proxy route ───────────────────────


def _mock_httpx(monkeypatch, handler):
    real_client = httpx.Client
    monkeypatch.setattr(
        asik_teritorial.httpx, "Client",
        lambda **kw: real_client(transport=httpx.MockTransport(handler), **kw),
    )


def test_fetch_locations_scopes_by_parent_and_dedups(monkeypatch):
    seen = []

    def handler(request):
        seen.append((request.url.path, request.read()))
        return httpx.Response(200, json={"data": [
            {"name": "Cipondoh", "code": "367101", "parent_code": "3671"},
            {"name": "Cipondoh", "code": "367101", "parent_code": "3671"},
            {"name": "Cipondoh", "code": "999999", "parent_code": "9999"},
            {"name": None, "code": "1"},
        ]})

    _mock_httpx(monkeypatch, handler)
    assert fetch_locations("district", "Cipondoh", "3671") == [("Cipondoh", "367101")]
    assert seen[0][0].endswith("/teritorial-service/district")


@pytest.mark.parametrize("resp", [httpx.Response(500), httpx.Response(200, text="<html>")])
def test_fetch_locations_errors(monkeypatch, resp):
    _mock_httpx(monkeypatch, lambda request: resp)
    with pytest.raises(TeritorialUnavailable):
        fetch_locations("province")


def _auth(sub: uuid.UUID, typ: str = "user") -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(sub, typ)}"}


@pytest.fixture(autouse=True)
def _no_revocation(monkeypatch):
    monkeypatch.setattr(deps, "is_revoked", lambda payload: False)


@pytest.fixture
def principal_override():
    def _set(typ):
        app.dependency_overrides[deps.get_principal] = lambda: deps.Principal(
            typ=typ, id=uuid.uuid4(), puskesmas_id=uuid.uuid4() if typ == "user" else None
        )
    yield _set
    app.dependency_overrides.pop(deps.get_principal, None)


class _IndexRedis:
    """In-memory stand-in for the Redis calls of the teritorial level index."""

    def __init__(self) -> None:
        self.hashes: dict[str, dict[str, str]] = {}
        self.kv: dict[str, str] = {}

    def exists(self, key):
        return int(key in self.hashes)

    def hget(self, key, field):
        return self.hashes.get(key, {}).get(field)

    def set(self, key, value, nx=False, ex=None):
        if nx and key in self.kv:
            return None
        self.kv[key] = value
        return True

    def delete(self, *keys):
        for k in keys:
            self.kv.pop(k, None)
            self.hashes.pop(k, None)

    def pipeline(self):
        rc = self

        class _Pipe:
            def delete(self, key):
                rc.hashes.pop(key, None)

            def hset(self, key, mapping):
                rc.hashes.setdefault(key, {}).update(mapping)

            def expire(self, key, ttl):
                pass

            def execute(self):
                pass

        return _Pipe()


@pytest.fixture
def index_redis(monkeypatch):
    rc = _IndexRedis()
    monkeypatch.setattr(asik_teritorial, "redis_client", lambda: rc)
    return rc


@pytest.mark.parametrize("typ", ["user", "admin"])
def test_asik_locations_route_for_user_and_admin(monkeypatch, principal_override, index_redis, typ):
    principal_override(typ)
    _mock_httpx(monkeypatch, lambda request: httpx.Response(
        200, json={"data": [{"name": "Kab. Demak", "code": "3321", "parent_code": "33"}]}
    ))
    r = TestClient(app).get("/asik-locations/city", params={"search": "demak", "parent_code": "33"})
    assert r.status_code == 200, r.text
    assert r.json() == [{"name": "Kab. Demak", "code": "3321"}]


def test_asik_locations_lists_children_without_search_from_one_download(
    monkeypatch, principal_override, index_redis,
):
    """No parent filter upstream: the whole level is paged in once, grouped by
    parent and cached — an empty search then lists the parent's children."""
    principal_override("user")
    pages = {
        1: [{"name": "Sumberejo", "code": "3321012003", "parent_code": "332101"},
            {"name": "X", "code": "1101010001", "parent_code": "110101"}],
        2: [{"name": "Banyumeneng", "code": "3321012001", "parent_code": "332101"}],
    }
    calls: list[dict] = []

    def handler(request):
        body = json.loads(request.content)
        calls.append(body)
        return httpx.Response(200, json={
            "data": pages[body["page"]],
            "pagination": {"page": body["page"], "total_records": 3, "total_pages": 2},
        })

    _mock_httpx(monkeypatch, handler)
    c = TestClient(app)
    r = c.get("/asik-locations/subdistrict", params={"parent_code": "332101"})
    assert r.status_code == 200, r.text
    assert r.json() == [
        {"name": "Banyumeneng", "code": "3321012001"},
        {"name": "Sumberejo", "code": "3321012003"},
    ]
    r = c.get("/asik-locations/subdistrict", params={"parent_code": "332101", "search": "sumb"})
    assert r.json() == [{"name": "Sumberejo", "code": "3321012003"}]
    assert len(calls) == 2  # second request served from the cache


def test_asik_locations_incomplete_download_is_not_cached(monkeypatch, principal_override, index_redis):
    principal_override("user")
    _mock_httpx(monkeypatch, lambda request: httpx.Response(200, json={
        "data": [{"name": "Mranggen", "code": "332101", "parent_code": "3321"}],
        "pagination": {"page": 1, "total_records": 5, "total_pages": 1},
    }))
    r = TestClient(app).get("/asik-locations/district", params={"parent_code": "3321"})
    assert r.status_code == 502
    assert index_redis.hashes == {}


def test_asik_locations_small_gap_in_large_level_is_accepted(
    monkeypatch, principal_override, index_redis,
):
    """total_records 2 ahead of the rows (plus a duplicate code), as ASIK's
    subdistrict list did on 2026-12-21: within 1 per 1000 → cached and served."""
    principal_override("user")
    rows = [{"name": f"Desa {i}", "code": f"33210120{i:04d}", "parent_code": "332101"}
            for i in range(2000)]
    rows.append(dict(rows[0]))  # duplicate code
    _mock_httpx(monkeypatch, lambda request: httpx.Response(200, json={
        "data": rows,
        "pagination": {"page": 1, "total_records": 2002, "total_pages": 1},
    }))
    r = TestClient(app).get("/asik-locations/district", params={"parent_code": "332101"})
    assert r.status_code == 200, r.text
    assert len(r.json()) == 2000
    assert index_redis.hashes


def test_asik_locations_lost_page_is_refused(monkeypatch, principal_override, index_redis):
    """A page that came back empty loses a whole page: far beyond the tolerance."""
    principal_override("user")
    monkeypatch.setattr(asik_teritorial, "_INDEX_PAGE_LIMIT", {"subdistrict": 1000})
    pages = {1: 1000, 2: 0, 3: 1000}  # page 2 lost

    def handler(request):
        n = json.loads(request.content)["page"]
        return httpx.Response(200, json={
            "data": [{"name": f"D{n}-{i}", "code": f"{n}{i:05d}", "parent_code": "332101"}
                     for i in range(pages[n])],
            "pagination": {"page": n, "total_records": 3000, "total_pages": 3},
        })

    _mock_httpx(monkeypatch, handler)
    r = TestClient(app).get("/asik-locations/subdistrict", params={"parent_code": "332101"})
    assert r.status_code == 502
    assert index_redis.hashes == {}


def test_asik_locations_gap_above_tolerance_is_refused(monkeypatch, principal_override, index_redis):
    principal_override("user")
    rows = [{"name": f"Desa {i}", "code": f"33210120{i:04d}", "parent_code": "332101"}
            for i in range(1997)]
    _mock_httpx(monkeypatch, lambda request: httpx.Response(200, json={
        "data": rows,
        "pagination": {"page": 1, "total_records": 2000, "total_pages": 1},
    }))
    r = TestClient(app).get("/asik-locations/district", params={"parent_code": "332101"})
    assert r.status_code == 502  # 3 missing > 2000 // 1000
    assert index_redis.hashes == {}


def test_asik_locations_route_502_when_asik_down(monkeypatch, principal_override, index_redis):
    principal_override("user")
    _mock_httpx(monkeypatch, lambda request: httpx.Response(503))
    r = TestClient(app).get("/asik-locations/province")
    assert r.status_code == 502
    assert r.json() == {"detail": "ASIK location service unavailable"}


# ───────────────────────────── claim parsing ──────────────────────────────────


def test_wilayah_claim_well_formed():
    raw = {
        "provinsi": {"kode": "33", "nama": " JAWA TENGAH "},
        "kabupaten": {"kode": 3321, "nama": None},
        "kecamatan": {"kode": "3321010", "nama": "MRANGGEN"},
        "kelurahan": None,
    }
    assert _opt_wilayah_claim({"wilayah": raw}) == {
        "provinsi": {"kode": "33", "nama": "JAWA TENGAH"},
        "kabupaten": {"kode": "3321", "nama": None},
        "kecamatan": {"kode": "3321010", "nama": "MRANGGEN"},
        "kelurahan": None,
    }


@pytest.mark.parametrize("raw", [
    None, "33", [1, 2], 42, {}, {"provinsi": None},
    {"provinsi": {"kode": ""}}, {"provinsi": {"kode": "3a"}}, {"provinsi": {"kode": True}},
    {"provinsi": {"kode": "1" * 17}}, {"provinsi": "33"},
])
def test_wilayah_claim_malformed_is_ignored(raw):
    assert _opt_wilayah_claim({"wilayah": raw}) is None


def test_wilayah_claim_bad_levels_dropped_individually():
    out = _opt_wilayah_claim({"wilayah": {
        "provinsi": {"kode": "33", "nama": 5}, "kabupaten": {"kode": "x"},
        "kecamatan": "junk", "kelurahan": {"kode": "3321012001", "nama": "N" * 300},
    }})
    assert out["provinsi"] == {"kode": "33", "nama": None}
    assert out["kabupaten"] is None and out["kecamatan"] is None
    assert len(out["kelurahan"]["nama"]) == 100


# ─────────────────────────────── SSO side ─────────────────────────────────────

ALAMAT = {
    k: {"name": n, "code": c} for k, (n, c) in {
        "provinsi": ("Jawa Tengah", "33"), "kota": ("Kab. Demak", "3321"),
        "kecamatan": ("Mranggen", "332101"), "kelurahan": ("Banyumeneng", "3321012001"),
    }.items()
}


def test_sso_stores_new_wilayah_and_enqueues_autofill(client, db, enqueued, pk_id):  # noqa: F811
    r = _post(client, _mint(wilayah=_w()))
    assert r.status_code == 200, r.text
    (sql, params), = db.updates
    assert "UPDATE puskesmas SET simpus_wilayah" in sql
    assert "puskesmas.deleted_at IS NULL" in sql
    assert params["simpus_wilayah"] == _w()
    assert enqueued == [pk_id]


def test_sso_unchanged_wilayah_no_update_but_enqueues_while_unset(client, db, enqueued, pk_id):  # noqa: F811
    db.puskesmas[SIMPUS_PK].simpus_wilayah = _w()
    assert _post(client, _mint(wilayah=_w())).status_code == 200
    assert db.updates == []
    assert enqueued == [pk_id]


@pytest.mark.parametrize("alamat", [ALAMAT])
def test_sso_never_enqueues_when_alamat_set(client, db, enqueued, alamat):  # noqa: F811
    db.puskesmas[SIMPUS_PK].asik_default_alamat = alamat
    assert _post(client, _mint(wilayah=_w())).status_code == 200
    assert enqueued == []


def test_sso_without_wilayah_neither_updates_nor_enqueues(client, db, enqueued):  # noqa: F811
    assert _post(client, _mint()).status_code == 200
    assert db.updates == [] and enqueued == []


def test_sso_without_claim_keeps_stored_wilayah_and_enqueues(client, db, enqueued, pk_id):  # noqa: F811
    db.puskesmas[SIMPUS_PK].simpus_wilayah = _w()
    assert _post(client, _mint()).status_code == 200
    assert db.updates == []
    assert enqueued == [pk_id]


@pytest.mark.parametrize("bad", ["x", 5, [1], {"provinsi": "33"}, {"provinsi": {"kode": "a"}}])
def test_sso_malformed_wilayah_is_ignored_not_401(client, db, enqueued, bad):  # noqa: F811
    r = _post(client, _mint(wilayah=bad))
    assert r.status_code == 200, r.text
    assert db.updates == [] and enqueued == []


def test_sso_provisioned_puskesmas_gets_wilayah_and_autofill(client, db, enqueued):  # noqa: F811
    r = _post(client, _mint(puskesmas_id=500, puskesmas_name="Puskesmas Uji", wilayah=_w()))
    assert r.status_code == 200, r.text
    (pk,) = db.created_puskesmas
    assert pk.simpus_wilayah == _w()
    assert db.updates == []  # stored at insert, no second write
    assert enqueued == [pk.id]


def test_sso_does_not_call_asik(client, db, monkeypatch):  # noqa: F811
    monkeypatch.setattr(resolver, "list_locations", ScriptedTeritorial(fail=True))
    assert _post(client, _mint(wilayah=_w())).status_code == 200


def test_enqueue_swallows_broker_errors(monkeypatch):
    # The real helper (the autouse `enqueued` fixture replaces it on auth_route).
    sent = []

    def boom(pid):
        sent.append(pid)
        raise ConnectionError("broker down")
    monkeypatch.setattr(auth_route.asik_alamat_autofill, "delay", boom)
    pid = uuid.uuid4()
    _REAL_ENQUEUE(pid)  # no raise
    assert sent == [str(pid)]


# ───────────────────────────── autofill task ──────────────────────────────────


class AutofillSession:
    def __init__(self, row):
        self.row = row
        self.closed = False

    def execute(self, _stmt):
        return SimpleNamespace(one_or_none=lambda: self.row)

    def rollback(self):
        pass

    def close(self):
        self.closed = True


@pytest.fixture
def autofill_env(monkeypatch, asik):
    writes = []

    def fake_write(_session, pid, alamat, *, updated_by, only_if_unset=False):
        writes.append((pid, alamat, updated_by, only_if_unset))
        return True

    monkeypatch.setattr(puskesmas_crud, "set_default_alamat", fake_write)

    def run(row):
        session = AutofillSession(row)
        monkeypatch.setattr(autofill_mod, "SessionLocal", lambda: session)
        return autofill_mod.autofill.run(str(PID)), session

    return run, writes


PID = uuid.uuid4()


def test_autofill_saves_full_match_only_if_unset(autofill_env):
    run, writes = autofill_env
    out, session = run(SimpleNamespace(
        simpus_wilayah=_w(kel=("3321012001", "BANYUMENENG")), asik_default_alamat=None,
    ))
    assert out["result"] == "saved" and session.closed
    ((pid, alamat, by, only_if_unset),) = writes
    assert (pid, alamat, by, only_if_unset) == (PID, ALAMAT, "Otomatis dari SIMPUS", True)


def test_autofill_partial_match_saves_nothing(autofill_env):
    run, writes = autofill_env
    out, _ = run(SimpleNamespace(simpus_wilayah=_w(kel=None), asik_default_alamat=None))
    assert (out["result"], out["levels"]) == ("partial", 3)
    assert writes == []


@pytest.mark.parametrize("row", [
    None,
    SimpleNamespace(simpus_wilayah=_w(), asik_default_alamat=ALAMAT),
    SimpleNamespace(simpus_wilayah=None, asik_default_alamat=None),
])
def test_autofill_skips(autofill_env, asik, row):
    run, writes = autofill_env
    out, _ = run(row)
    assert out["result"] == "skipped"
    assert writes == [] and asik.calls == []


def test_autofill_retry_policy():
    task = autofill_mod.autofill
    assert task.name == "asik_alamat.autofill"
    assert task.max_retries == 2
    assert TeritorialUnavailable in task.autoretry_for


def test_autofill_registered_with_worker():
    from app.celery_app import celery_app

    assert "app.tasks.asik_alamat" in celery_app.conf.include


# ───────────────────── GET / PUT /me/puskesmas/alamat-default ─────────────────

URL = "/me/puskesmas/alamat-default"
PK_A = uuid.uuid4()
USER_A = uuid.uuid4()


class MeSession:
    """Staff lookup (users JOIN puskesmas), the alamat SELECT and the alamat
    UPDATE (applied to the in-memory row)."""

    def __init__(self, **row):
        self.row = {
            "asik_default_alamat": None, "simpus_wilayah": None,
            "asik_alamat_updated_by": None, "asik_alamat_updated_at": None, **row,
        }
        self.updates: list[tuple[str, dict]] = []
        self.commits = 0

    def execute(self, stmt):
        compiled = stmt.compile()
        sql, params = str(compiled), dict(compiled.params)
        if isinstance(stmt, sa.Update):
            self.updates.append((sql, params))
            for k in ("asik_default_alamat", "asik_alamat_updated_by", "asik_alamat_updated_at"):
                self.row[k] = params[k]
            return SimpleNamespace(rowcount=1)
        if "FROM users" in sql:
            row = (PK_A, "Petugas Uji", "petugas") if USER_A in params.values() else None
            return SimpleNamespace(one_or_none=lambda: row)
        r = self.row
        return SimpleNamespace(one_or_none=lambda: (
            r["asik_default_alamat"], r["simpus_wilayah"],
            r["asik_alamat_updated_by"], r["asik_alamat_updated_at"],
        ))

    def commit(self):
        self.commits += 1


@pytest.fixture
def me_db():
    holder = {"s": MeSession()}
    app.dependency_overrides[get_db] = lambda: holder["s"]
    yield holder
    app.dependency_overrides.pop(get_db, None)


@pytest.mark.parametrize("method", ["get", "put"])
def test_me_alamat_admin_token_refused(method):
    kwargs = {"json": ALAMAT} if method == "put" else {}
    r = getattr(TestClient(app), method)(URL, headers=_auth(uuid.uuid4(), "admin"), **kwargs)
    assert r.status_code == 403
    assert r.json() == {"detail": "User token required"}


def test_me_alamat_unknown_user_refused(me_db):
    r = TestClient(app).put(URL, headers=_auth(uuid.uuid4()), json=ALAMAT)
    assert r.status_code == 403
    assert me_db["s"].updates == []


def test_me_alamat_get_with_saran(me_db, asik):
    me_db["s"] = MeSession(simpus_wilayah=_w(kel=None))
    r = TestClient(app).get(URL, headers=_auth(USER_A))
    assert r.status_code == 200, r.text
    assert r.json() == {
        "alamat": None,
        "saran": {
            "provinsi": ALAMAT["provinsi"], "kota": ALAMAT["kota"],
            "kecamatan": ALAMAT["kecamatan"], "kelurahan": None,
        },
        "diubah_oleh": None, "diubah_pada": None,
    }
    assert me_db["s"].commits == 0


def test_me_alamat_get_resolver_error_saran_null(me_db, monkeypatch):
    monkeypatch.setattr(resolver, "list_locations", ScriptedTeritorial(fail=True))
    me_db["s"] = MeSession(simpus_wilayah=_w())
    r = TestClient(app).get(URL, headers=_auth(USER_A))
    assert r.status_code == 200
    assert r.json()["saran"] is None


def test_me_alamat_get_no_wilayah_no_saran_no_asik_call(me_db, asik):
    body = TestClient(app).get(URL, headers=_auth(USER_A)).json()
    assert body["alamat"] is None and body["saran"] is None
    assert asik.calls == []


def test_me_alamat_get_set_alamat_skips_resolver(me_db, asik):
    at = datetime(2026, 12, 15, 3, 0, tzinfo=UTC)
    me_db["s"] = MeSession(
        asik_default_alamat=ALAMAT, simpus_wilayah=_w(),
        asik_alamat_updated_by="Otomatis dari SIMPUS", asik_alamat_updated_at=at,
    )
    body = TestClient(app).get(URL, headers=_auth(USER_A)).json()
    assert body["alamat"] == ALAMAT and body["saran"] is None
    assert body["diubah_oleh"] == "Otomatis dari SIMPUS"
    assert datetime.fromisoformat(body["diubah_pada"]) == at
    assert asik.calls == []


def test_me_alamat_put_writes_with_audit(me_db, asik):
    me_db["s"] = MeSession(simpus_wilayah=_w())
    r = TestClient(app).put(URL, headers=_auth(USER_A), json=ALAMAT)
    assert r.status_code == 200, r.text
    ((sql, params),) = me_db["s"].updates
    assert "puskesmas.deleted_at IS NULL" in sql
    assert "jsonb_typeof" not in sql  # petugas may replace a set alamat
    assert params["id_1"] == PK_A
    body = r.json()
    assert body["alamat"] == ALAMAT and body["saran"] is None
    assert body["diubah_oleh"] == "Petugas Uji (petugas)"
    assert body["diubah_pada"] is not None
    assert asik.calls == []


@pytest.mark.parametrize("body", [
    {k: v for k, v in ALAMAT.items() if k != "kelurahan"},
    {**ALAMAT, "kota": None},
    {**ALAMAT, "kota": {"name": "x"}},
])
def test_me_alamat_put_requires_all_levels(me_db, body):
    r = TestClient(app).put(URL, headers=_auth(USER_A), json=body)
    assert r.status_code == 422
    assert me_db["s"].updates == []


def test_me_alamat_put_soft_deleted_puskesmas_403(me_db, monkeypatch):
    s = me_db["s"]
    orig = s.execute

    def no_rows(stmt):
        if isinstance(stmt, sa.Update):
            return SimpleNamespace(rowcount=0)
        return orig(stmt)

    monkeypatch.setattr(s, "execute", no_rows)
    r = TestClient(app).put(URL, headers=_auth(USER_A), json=ALAMAT)
    assert r.status_code == 403


def test_me_saran_helper_handles_unexpected_errors(monkeypatch):
    def boom(_):
        raise AttributeError("bad payload")
    monkeypatch.setattr(me_route, "resolve_alamat", boom)
    assert me_route._saran(PK_A, _w()) is None


# ───────────────────── real Postgres (self-skip) ──────────────────────────────


def _db_available() -> bool:
    try:
        from app.database import engine

        with engine.connect() as conn:
            conn.execute(sa.text(
                "SELECT simpus_wilayah, asik_alamat_updated_at, asik_alamat_updated_by "
                "FROM puskesmas LIMIT 1"
            ))
        return True
    except sa.exc.SQLAlchemyError:
        return False


@pytest.fixture
def real_db():
    if not _db_available():
        pytest.skip("Postgres (migrated to 0045) not reachable")
    from app.database import SessionLocal, engine

    conn = engine.connect()
    trans = conn.begin()
    session = SessionLocal(bind=conn, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        trans.rollback()
        conn.close()


def _alamat_row(session, pid):
    session.expire_all()
    return session.execute(
        sa.select(
            Puskesmas.asik_default_alamat, Puskesmas.asik_alamat_updated_by,
            Puskesmas.asik_alamat_updated_at,
        ).where(Puskesmas.id == pid)
    ).one()


def test_set_default_alamat_only_if_unset_db(real_db):
    pk = Puskesmas(name=f"uji-alamat-{uuid.uuid4()}")
    real_db.add(pk)
    real_db.commit()
    other = {**ALAMAT, "kelurahan": {"name": "Kebonbatur", "code": "3321012002"}}
    # SQL NULL → written.
    assert puskesmas_crud.set_default_alamat(
        real_db, pk.id, ALAMAT, updated_by="Otomatis dari SIMPUS", only_if_unset=True
    )
    # Already set → the autofill never overwrites.
    assert not puskesmas_crud.set_default_alamat(
        real_db, pk.id, other, updated_by="Otomatis dari SIMPUS", only_if_unset=True
    )
    assert _alamat_row(real_db, pk.id)[:2] == (ALAMAT, "Otomatis dari SIMPUS")
    # Petugas / unconditional write replaces it.
    assert puskesmas_crud.set_default_alamat(real_db, pk.id, other, updated_by="P (petugas)")
    assert _alamat_row(real_db, pk.id)[:2] == (other, "P (petugas)")
    # A JSON null (explicit None through the ORM) counts as unset.
    real_db.execute(
        sa.update(Puskesmas).where(Puskesmas.id == pk.id, Puskesmas.deleted_at.is_(None))
        .values(asik_default_alamat=sa.text("'null'::jsonb"))
    )
    real_db.commit()
    assert puskesmas_crud.set_default_alamat(
        real_db, pk.id, ALAMAT, updated_by="Otomatis dari SIMPUS", only_if_unset=True
    )
    # Soft-deleted → nothing written.
    real_db.execute(
        sa.update(Puskesmas).where(Puskesmas.id == pk.id).values(deleted_at=sa.func.now())
    )
    real_db.commit()
    assert not puskesmas_crud.set_default_alamat(real_db, pk.id, other, updated_by="x")


def test_autofill_task_db(real_db, monkeypatch, asik):
    pk = Puskesmas(
        name=f"uji-autofill-{uuid.uuid4()}", simpus_wilayah=_w(kel=("3321012001", "BANYUMENENG"))
    )
    real_db.add(pk)
    real_db.commit()
    monkeypatch.setattr(autofill_mod, "SessionLocal", lambda: real_db)
    monkeypatch.setattr(real_db, "close", lambda: None)
    assert autofill_mod.autofill.run(str(pk.id))["result"] == "saved"
    alamat, by, at = _alamat_row(real_db, pk.id)
    assert (alamat, by) == (ALAMAT, "Otomatis dari SIMPUS") and at is not None
    assert autofill_mod.autofill.run(str(pk.id))["result"] == "skipped"


def test_me_alamat_round_trip_db(real_db, asik):
    from app.models.user import User

    pk = Puskesmas(name=f"uji-me-alamat-{uuid.uuid4()}", simpus_wilayah=_w(kel=None))
    real_db.add(pk)
    real_db.flush()
    user = User(full_name="Petugas Uji", username="petugas.alamat", puskesmas_id=pk.id)
    real_db.add(user)
    real_db.commit()
    app.dependency_overrides[get_db] = lambda: real_db
    try:
        c = TestClient(app)
        h = _auth(user.id)
        body = c.get(URL, headers=h).json()
        assert body["alamat"] is None and body["saran"]["kecamatan"] == ALAMAT["kecamatan"]
        r = c.put(URL, headers=h, json=ALAMAT)
        assert r.status_code == 200, r.text
        assert (r.json()["alamat"], r.json()["diubah_oleh"]) == (ALAMAT, "Petugas Uji (petugas)")
        assert c.get(URL, headers=h).json()["alamat"] == ALAMAT
    finally:
        app.dependency_overrides.pop(get_db, None)


def test_admin_create_update_audit_alamat_db(real_db, monkeypatch):
    from app.api.routes import puskesmas as puskesmas_route

    monkeypatch.setattr(puskesmas_route, "_alamat_label", lambda _session, admin_id: "admin@test.com")
    app.dependency_overrides[get_db] = lambda: real_db
    app.dependency_overrides[deps.get_current_admin_id] = lambda: uuid.uuid4()
    try:
        c = TestClient(app)
        r = c.post("/puskesmas", json={"name": f"uji-{uuid.uuid4()}"})
        assert r.status_code == 201, r.text
        pid = uuid.UUID(r.json()["id"])
        assert _alamat_row(real_db, pid)[1:] == (None, None)  # no alamat → no audit
        r = c.patch(f"/puskesmas/{pid}", json={"name": "ganti nama"})
        assert r.status_code == 200, r.text
        assert _alamat_row(real_db, pid)[1] is None
        r = c.patch(f"/puskesmas/{pid}", json={"asik_default_alamat": ALAMAT})
        assert r.status_code == 200, r.text
        alamat, by, at1 = _alamat_row(real_db, pid)
        assert (alamat, by) == (ALAMAT, "admin@test.com") and at1 is not None
        # Same alamat again → not a change, audit untouched.
        real_db.execute(
            sa.update(Puskesmas).where(Puskesmas.id == pid, Puskesmas.deleted_at.is_(None))
            .values(asik_alamat_updated_by="someone else")
        )
        real_db.commit()
        assert c.patch(f"/puskesmas/{pid}", json={"asik_default_alamat": ALAMAT}).status_code == 200
        assert _alamat_row(real_db, pid)[1] == "someone else"
        r = c.post("/puskesmas", json={"name": f"uji-{uuid.uuid4()}", "asik_default_alamat": ALAMAT})
        assert r.status_code == 201, r.text
        assert _alamat_row(real_db, uuid.UUID(r.json()["id"]))[1] == "admin@test.com"
    finally:
        app.dependency_overrides.pop(get_db, None)
        app.dependency_overrides.pop(deps.get_current_admin_id, None)
