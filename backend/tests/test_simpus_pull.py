"""SIMPUS source: HTTP client (service credential + id_puskesmas echo), the
pull task's configuration gates, and the removed per-puskesmas credential.

The DB upsert/delete mirror (app.tasks.simpus.store_visits) needs Postgres
(ON CONFLICT) and was verified end-to-end against a local SIDAK-BE.
"""

import base64
import typing
import uuid
from datetime import date
from types import SimpleNamespace

import httpx
import pytest
from fastapi.testclient import TestClient

from app.api import deps
from app.config import settings
from app.crud import puskesmas as crud
from app.integrations.simpus import SimpusError, _chunks, fetch_ckg_visits
from app.main import app
from app.tasks import simpus as simpus_task

PK = 77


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
        return httpx.Response(
            200, json={"error": False, "id_puskesmas": PK, "data": [{"id_kunjungan": a}]}
        )

    with httpx.Client(transport=httpx.MockTransport(handler)) as c:
        out = fetch_ckg_visits(
            "https://h/simpus-api/", "u", "t:k", PK, date(2026, 1, 1), date(2026, 2, 5), client=c
        )

    assert [i["id_kunjungan"] for i in out] == ["2026-01-01", "2026-02-01"]
    assert seen[0].url.path == "/simpus-api/ckgpull/kunjungan"
    assert seen[0].headers["X-Authorization"] == "Basic " + base64.b64encode(b"u:t:k").decode()
    assert seen[0].url.params["tanggal_akhir"] == "2026-01-31"
    assert [r.url.params["id_puskesmas"] for r in seen] == [str(PK), str(PK)]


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
        fetch_ckg_visits("https://h/api", "u", "t", PK, date(2026, 1, 1), date(2026, 1, 1), client=c)


@pytest.mark.parametrize("echo", [
    pytest.param({"id_puskesmas": 78}, id="other-puskesmas"),
    pytest.param({}, id="missing-echo-old-sidak-be"),
    pytest.param({"id_puskesmas": "77"}, id="string"),
    pytest.param({"id_puskesmas": True}, id="bool"),
    pytest.param({"id_puskesmas": None}, id="null"),
])
def test_fetch_fails_when_echo_does_not_match(echo):
    def handler(_req):
        return httpx.Response(200, json={"error": False, "data": [{"id_kunjungan": 1}], **echo})

    with httpx.Client(transport=httpx.MockTransport(handler)) as c, pytest.raises(
        SimpusError, match="does not match"
    ):
        fetch_ckg_visits("https://h/api", "u", "t", PK, date(2026, 1, 1), date(2026, 1, 1), client=c)


def test_fetch_mismatch_in_a_later_chunk_fails_whole_fetch():
    def handler(req):
        pid = PK if req.url.params["tanggal_awal"] == "2026-01-01" else PK + 1
        return httpx.Response(200, json={"error": False, "id_puskesmas": pid, "data": []})

    with httpx.Client(transport=httpx.MockTransport(handler)) as c, pytest.raises(SimpusError):
        fetch_ckg_visits("https://h/api", "u", "t", PK, date(2026, 1, 1), date(2026, 2, 5), client=c)


# ───────────────────────── pull task (DB + HTTP faked) ─────────────────────────


class _PullDB:
    def __init__(self, simpus_id):
        self.simpus_id = simpus_id
        self.stmts: list = []
        self.closed = False

    def scalar(self, stmt):
        self.stmts.append(stmt)
        return self.simpus_id

    def scalars(self, stmt):
        self.stmts.append(stmt)
        return type("R", (), {"all": lambda _self: [uuid.uuid4(), uuid.uuid4()]})()

    def close(self):
        self.closed = True


@pytest.fixture
def configured(monkeypatch):
    monkeypatch.setattr(settings, "SIMPUS_API_URL", "https://sidak.example.id/api")
    monkeypatch.setattr(settings, "SIMPUS_PULL_USERNAME", "ckg-ai")
    monkeypatch.setattr(settings, "SIMPUS_PULL_TOKEN", "f" * 64)


def _no_http(*a, **k):
    raise AssertionError("must not call SIMPUS")


def test_pull_uses_settings_credential_and_simpus_id(monkeypatch, configured):
    fake = _PullDB(PK)
    calls, stored = [], []
    monkeypatch.setattr(simpus_task, "SessionLocal", lambda: fake)
    monkeypatch.setattr(simpus_task, "fetch_ckg_visits", lambda *a, **k: calls.append(a) or [{"x": 1}])
    monkeypatch.setattr(
        simpus_task, "store_visits", lambda db, pid, s, e, items: stored.append(items) or {"stored": 1}
    )
    pid = uuid.uuid4()
    out = simpus_task.pull(str(pid), "2026-01-01", "2026-01-02")
    assert out["stored"] == 1
    assert calls == [(
        "https://sidak.example.id/api", "ckg-ai", "f" * 64, PK, date(2026, 1, 1), date(2026, 1, 2),
    )]
    assert stored == [[{"x": 1}]]
    sql = str(fake.stmts[0].compile())
    assert "simpus_puskesmas_id" in sql and "simpus_cred" not in sql and "simpus_api_url" not in sql
    assert fake.closed


def test_pull_mismatch_stores_nothing(monkeypatch, configured):
    """The echo check runs inside the fetch, before store_visits (which deletes
    the mirror window) — a mismatch must leave the mirror untouched."""
    def handler(_req):
        return httpx.Response(200, json={"error": False, "id_puskesmas": PK + 1, "data": []})

    real_client = httpx.Client(transport=httpx.MockTransport(handler))
    monkeypatch.setattr(simpus_task, "SessionLocal", lambda: _PullDB(PK))
    monkeypatch.setattr(
        simpus_task, "fetch_ckg_visits",
        lambda *a, **k: fetch_ckg_visits(*a, client=real_client),
    )
    monkeypatch.setattr(simpus_task, "store_visits", _no_http)
    with pytest.raises(SimpusError):
        simpus_task.pull(str(uuid.uuid4()), "2026-01-01", "2026-01-01")


@pytest.mark.parametrize("unset", ["SIMPUS_API_URL", "SIMPUS_PULL_USERNAME", "SIMPUS_PULL_TOKEN"])
def test_pull_refuses_when_not_configured(monkeypatch, configured, unset):
    monkeypatch.setattr(settings, unset, None)
    assert settings.simpus_pull_configured is False
    monkeypatch.setattr(simpus_task, "SessionLocal", _no_http)
    monkeypatch.setattr(simpus_task, "fetch_ckg_visits", _no_http)
    with pytest.raises(ValueError, match="belum dikonfigurasi"):
        simpus_task.pull(str(uuid.uuid4()), "2026-01-01", "2026-01-01")


def test_pull_refuses_unlinked_puskesmas(monkeypatch, configured):
    monkeypatch.setattr(simpus_task, "SessionLocal", lambda: _PullDB(None))
    monkeypatch.setattr(simpus_task, "fetch_ckg_visits", _no_http)
    with pytest.raises(ValueError, match="belum terhubung ke SIMPUS"):
        simpus_task.pull(str(uuid.uuid4()), "2026-01-01", "2026-01-01")


def test_pull_due_skips_when_not_configured(monkeypatch):
    monkeypatch.setattr(settings, "SIMPUS_PULL_TOKEN", None)
    monkeypatch.setattr(simpus_task, "SessionLocal", _no_http)
    monkeypatch.setattr(simpus_task.pull, "delay", _no_http)
    assert simpus_task.pull_due() == 0


def test_pull_due_enqueues_linked_puskesmas(monkeypatch, configured):
    fake = _PullDB(None)
    enqueued = []
    monkeypatch.setattr(simpus_task, "SessionLocal", lambda: fake)
    monkeypatch.setattr(simpus_task.pull, "delay", lambda *a: enqueued.append(a))
    assert simpus_task.pull_due() == 2
    assert len(enqueued) == 2
    sql = str(fake.stmts[0].compile())
    assert "simpus_puskesmas_id IS NOT NULL" in sql and "simpus_cred" not in sql


# ─────────────── per-puskesmas SIMPUS credential surface removed ───────────────


def test_simpus_cred_kind_removed():
    assert typing.get_args(crud.CredKind) == ("epus", "asik")
    assert set(crud.CRED_ATTR) == {"epus", "asik"}


def test_simpus_cred_route_rejected():
    app.dependency_overrides[deps.get_internal_admin_principal] = lambda: deps.Principal(
        id=uuid.uuid4(), typ="admin", puskesmas_id=None
    )
    try:
        r = TestClient(app).put(
            f"/puskesmas/{uuid.uuid4()}/credentials/simpus", json={"email": "u", "password": "t"}
        )
    finally:
        app.dependency_overrides.pop(deps.get_internal_admin_principal, None)
    assert r.status_code == 422


# ───────────── admin link: puskesmas.simpus_puskesmas_id (create/update) ───────


class _ConflictDB:
    def __init__(self):
        self.rollbacks = 0

    def add(self, _obj):
        pass

    def commit(self):
        from sqlalchemy.exc import IntegrityError

        raise IntegrityError("INSERT", {}, Exception("uq simpus_puskesmas_id"))

    def rollback(self):
        self.rollbacks += 1


def test_puskesmas_schemas_expose_link_not_simpus_credential():
    from app.schemas.puskesmas import PuskesmasDetailOut, PuskesmasOut, PuskesmasUpdate

    assert "simpus_puskesmas_id" in PuskesmasOut.model_fields
    assert "simpus_api_url" not in PuskesmasOut.model_fields
    assert "simpus_api_url" not in PuskesmasUpdate.model_fields
    assert "is_simpus_cred_set" not in PuskesmasDetailOut.model_fields


@pytest.mark.parametrize("value", [0, -1, 2_147_483_648])
def test_puskesmas_create_rejects_bad_simpus_id(value):
    from pydantic import ValidationError

    from app.schemas.puskesmas import PuskesmasCreate, PuskesmasUpdate

    with pytest.raises(ValidationError):
        PuskesmasCreate(name="x", simpus_puskesmas_id=value)
    with pytest.raises(ValidationError):
        PuskesmasUpdate(simpus_puskesmas_id=value)
    assert PuskesmasUpdate(simpus_puskesmas_id=None).model_dump(exclude_unset=True) == {
        "simpus_puskesmas_id": None,  # explicit null clears the link
    }


def test_puskesmas_create_duplicate_simpus_id_is_409():
    fake = _ConflictDB()
    app.dependency_overrides[deps.get_current_admin_id] = uuid.uuid4
    app.dependency_overrides[deps.get_db] = lambda: fake
    try:
        r = TestClient(app).post("/puskesmas", json={"name": "Uji", "simpus_puskesmas_id": 77})
    finally:
        app.dependency_overrides.pop(deps.get_current_admin_id, None)
        app.dependency_overrides.pop(deps.get_db, None)
    assert r.status_code == 409
    assert r.json() == {"detail": "ID SIMPUS ini sudah dipakai puskesmas lain"}
    assert fake.rollbacks == 1


# ─────────────── cron SIMPUS step: config gate (offline, faked run) ────────────


class _AdvanceDB:
    def __init__(self, run, simpus_id):
        self.run, self.simpus_id = run, simpus_id

    def scalar(self, stmt):
        from app.models.cron_run import CronRun
        from app.models.puskesmas import Puskesmas

        entity = stmt.column_descriptions[0]["entity"]
        if entity is CronRun:
            return self.run
        assert entity is Puskesmas
        return self.simpus_id

    def close(self):
        pass


@pytest.mark.parametrize("configured_,simpus_id,expected", [
    (False, PK, simpus_task.NOT_CONFIGURED_MSG),
    (True, None, simpus_task.NOT_LINKED_MSG),
    (True, PK, None),  # usable → dispatched
])
def test_cron_simpus_step_gate(monkeypatch, configured, configured_, simpus_id, expected):
    from app.models.cron_config import CronSourceScope, CronSyncMode
    from app.models.cron_run import CronRunStatus, CronStep
    from app.tasks import cron as cron_mod

    if not configured_:
        monkeypatch.setattr(settings, "SIMPUS_PULL_TOKEN", None)
    run = SimpleNamespace(
        id=uuid.uuid4(), status=CronRunStatus.PENDING, cron_config_id=None,
        puskesmas_id=uuid.uuid4(),
    )
    failed, dispatched = [], []
    monkeypatch.setattr(cron_mod, "SessionLocal", lambda: _AdvanceDB(run, simpus_id))
    monkeypatch.setattr(cron_mod, "_redis", lambda: SimpleNamespace(get=lambda k: None))
    monkeypatch.setattr(cron_mod, "_resolve_source_scope", lambda r: CronSourceScope.BOTH)
    monkeypatch.setattr(cron_mod, "_resolve_sync_mode", lambda db, r: CronSyncMode.OFF)
    monkeypatch.setattr(cron_mod, "_resolve_create_new", lambda db, r: False)
    monkeypatch.setattr(cron_mod, "_previous_step_failed", lambda *a: None)
    monkeypatch.setattr(
        cron_mod.cron_run_crud, "mark_failed",
        lambda db, r, step, err, now: failed.append((step, err)),
    )
    monkeypatch.setattr(cron_mod, "_propagate_run_failed_to_backfill", lambda *a: None)
    # Stop right after the gate: the next thing advance does is mark_running.
    monkeypatch.setattr(
        cron_mod.cron_run_crud, "mark_running", lambda *a: dispatched.append(True) or False
    )
    cron_mod.advance.run(str(run.id), CronStep.SIMPUS.value)
    if expected is None:
        assert failed == [] and dispatched == [True]
    else:
        assert failed == [(CronStep.SIMPUS, expected)] and dispatched == []


def test_puskesmas_update_duplicate_simpus_id_is_409():
    class _UpdateConflictDB(_ConflictDB):
        def scalar(self, _stmt):
            return SimpleNamespace(simpus_puskesmas_id=None)

    fake = _UpdateConflictDB()
    app.dependency_overrides[deps.get_current_admin_id] = uuid.uuid4
    app.dependency_overrides[deps.get_db] = lambda: fake
    try:
        r = TestClient(app).patch(f"/puskesmas/{uuid.uuid4()}", json={"simpus_puskesmas_id": 77})
    finally:
        app.dependency_overrides.pop(deps.get_current_admin_id, None)
        app.dependency_overrides.pop(deps.get_db, None)
    assert r.status_code == 409
    assert r.json() == {"detail": "ID SIMPUS ini sudah dipakai puskesmas lain"}
    assert fake.rollbacks == 1
