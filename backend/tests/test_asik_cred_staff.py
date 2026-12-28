"""Petugas-managed ASIK credential (/me/puskesmas/asik-credential) and the ASIK
login breaker.

Offline tests: auth refusals, marker detection, the scraper<->backend marker
contract, and `_execute_sync` / `_run_register` against a FAKED subprocess.
The ``*_db`` tests use a real, migrated Postgres inside a rolled-back
transaction and self-skip when none is reachable. Nothing here talks to ASIK.
"""

import io
import subprocess
import uuid
from datetime import UTC, date, datetime
from pathlib import Path
from types import SimpleNamespace

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from app.api import deps
from app.api.deps import get_db
from app.core.security import create_access_token
from app.crud import puskesmas as puskesmas_crud
from app.main import app
from app.models.admin import Admin
from app.models.patient import MatchStatus, Patient
from app.models.puskesmas import Puskesmas
from app.models.scrape_job import ScrapeJob, ScrapeKind, ScrapeStatus, TriggererType
from app.models.sync_job import SyncJob, SyncStatus
from app.models.user import User
from app.services import asik_login_breaker as breaker
from app.tasks import create_patient as create_mod
from app.tasks import scrape as scrape_mod
from app.tasks import sync as sync_mod

ME = "/me/puskesmas/asik-credential"
REPO = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def _no_revocation(monkeypatch):
    monkeypatch.setattr(deps, "is_revoked", lambda payload: False)


@pytest.fixture
def sessions_root(tmp_path, monkeypatch):
    root = tmp_path / "sessions"
    monkeypatch.setattr(scrape_mod.settings, "SCRAPER_SESSIONS_ROOT", str(root))
    return root


def _auth(sub: uuid.UUID, typ: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {create_access_token(sub, typ)}"}


class FakeRedis:
    def __init__(self):
        self.lists: dict[str, list[str]] = {}
        self.published: list[tuple[str, str]] = []

    def rpush(self, key, value):
        self.lists.setdefault(key, []).append(value)

    def ltrim(self, *a):
        pass

    def expire(self, *a):
        pass

    def publish(self, chan, msg):
        self.published.append((chan, msg))

    def get(self, key):
        return None

    def lrange(self, key, start, end):
        return self.lists.get(key, [])[start:]


# ───────────────────────────── offline: auth ──────────────────────────────────


@pytest.mark.parametrize("method", ["get", "put", "delete"])
def test_admin_token_refused_on_me_routes(method):
    client = TestClient(app)
    kwargs = {"json": {"email": "a", "password": "b"}} if method == "put" else {}
    r = getattr(client, method)(ME, headers=_auth(uuid.uuid4(), "admin"), **kwargs)
    assert r.status_code == 403
    assert r.json() == {"detail": "User token required"}


@pytest.mark.parametrize(
    "method,path",
    [
        ("put", "/puskesmas/{id}/credentials/asik"),
        ("delete", "/puskesmas/{id}/credentials/asik"),
        ("post", "/puskesmas/{id}/credentials/asik/decrypt"),
        ("post", "/puskesmas/{id}/asik-login/resume"),
    ],
)
def test_user_token_refused_on_admin_credential_routes(method, path):
    client = TestClient(app)
    kwargs = {"json": {"email": "a", "password": "b"}} if method == "put" else {}
    r = getattr(client, method)(
        path.format(id=uuid.uuid4()), headers=_auth(uuid.uuid4(), "user"), **kwargs
    )
    assert r.status_code == 403
    assert r.json() == {"detail": "Admin token required"}


# ───────────────────── offline: markers + faked subprocess ────────────────────


def test_scraper_prints_the_markers_the_backend_counts():
    # §12.3: a rename on either side would silently disable the breaker.
    src = (REPO / "scrapers/asik/helpers/auth.py").read_text()
    assert f'print("{breaker.LOGIN_EXHAUSTED_MARKER}", flush=True)' in src
    assert f'print(f"{breaker.LOGIN_MODAL_MARKER} {{modal_text}}", flush=True)' in src
    # Printed right before a login-giving-up raise, never somewhere unrelated.
    # Two exits print it: the 20-attempt exhaustion and ASIK's "Email atau
    # kata sandi Anda salah" dialog (stop at once, see _classify_login_modal).
    marker = f'print("{breaker.LOGIN_EXHAUSTED_MARKER}", flush=True)'
    tails = [src[i:i + 200] for i in range(len(src)) if src.startswith(marker, i)]
    assert len(tails) == 2
    assert all(t[len(marker):].lstrip().startswith("raise RuntimeError(") for t in tails)
    joined = "".join(tails)
    assert "raise RuntimeError(f\"Login failed after {max_attempts} CAPTCHA attempts.\")" in joined
    assert 'if kind == "credentials":' in src[src.index(marker) - 400:src.index(marker)]


def test_drain_collects_exhausted_marker_and_still_logs_it():
    rc = FakeRedis()
    markers: set[str] = set()
    out = io.StringIO("CAPTCHA attempt 20/20\nASIK_LOGIN_MODAL: Belum berhasil masuk Ok\nASIK_LOGIN_EXHAUSTED\n")
    scrape_mod._drain_to_redis(out, rc, "log", "chan", [], markers)
    assert markers == {breaker.LOGIN_EXHAUSTED_MARKER}
    assert "ASIK_LOGIN_MODAL: Belum berhasil masuk Ok" in rc.lists["log"]

    markers2: set[str] = set()
    scrape_mod._drain_to_redis(
        io.StringIO("ASIK_LOGIN_EXHAUSTED is not a substring match\n"), rc, "log", "chan", [], markers2
    )
    assert markers2 == set()


class FakePopen:
    def __init__(self, lines: list[str], returncode: int):
        self.stdout = io.StringIO("".join(f"{ln}\n" for ln in lines))
        self.returncode = returncode
        self.pid = 1

    def poll(self):
        return self.returncode

    def communicate(self, timeout=None):
        return self.stdout.read(), None


class FakeSampler:
    def __init__(self, *a, **k):
        pass

    def start(self):
        return self

    def stop(self):
        return None


def _fake_sync_env(monkeypatch, tmp_path, lines, returncode):
    calls = SimpleNamespace(failed=[], exhausted=[])
    monkeypatch.setattr(subprocess, "Popen", lambda *a, **k: FakePopen(lines, returncode))
    monkeypatch.setattr(sync_mod, "ResourceSampler", FakeSampler)
    monkeypatch.setattr(sync_mod, "_asik_session_dir", lambda pid: tmp_path)
    monkeypatch.setattr(
        sync_mod, "sync_job_crud",
        SimpleNamespace(
            mark_running=lambda *a, **k: None,
            mark_failed=lambda db, job, msg, *a, **k: calls.failed.append(msg),
        ),
    )
    monkeypatch.setattr(
        breaker, "record_login_exhausted",
        lambda db, pid: calls.exhausted.append(pid) or False,
    )
    return calls


def _run_execute_sync():
    job = SimpleNamespace(id=uuid.uuid4(), puskesmas_id=uuid.uuid4(), patient_id=uuid.uuid4())
    patient = SimpleNamespace(nik="3201010101010001", filter_date=date(2026, 12, 1))
    status = sync_mod._execute_sync(
        db=SimpleNamespace(commit=lambda: None, rollback=lambda: None),
        redis_client=FakeRedis(), job=job, patient=patient,
        base_url_full="https://asik.example.id", creds={"email": "x", "password": "y"},
        captcha_solver={}, merged={}, forms_total=0, headless=True,
        celery_task_id="t", cancel_key_str="cancel",
    )
    return status, job


def test_execute_sync_counts_exhausted_login_and_reports_it(monkeypatch, tmp_path):
    calls = _fake_sync_env(
        monkeypatch, tmp_path, ["CAPTCHA attempt 20/20", "ASIK_LOGIN_EXHAUSTED", "Traceback"], 1
    )
    status, job = _run_execute_sync()
    assert status == "login_exhausted"
    assert calls.exhausted == [job.puskesmas_id]
    assert len(calls.failed) == 1


def test_execute_sync_plain_failure_is_not_a_login_failure(monkeypatch, tmp_path):
    calls = _fake_sync_env(monkeypatch, tmp_path, ["boom"], 1)
    status, _ = _run_execute_sync()
    assert status == "failed"
    assert calls.exhausted == []


@pytest.mark.parametrize("streamed", [False, True])
def test_run_register_flags_exhausted_login(monkeypatch, tmp_path, streamed):
    monkeypatch.setattr(
        subprocess, "Popen", lambda *a, **k: FakePopen(["ASIK_LOGIN_EXHAUSTED"], 1)
    )
    kwargs = (
        {"redis_client": FakeRedis(), "log_key": "l", "stream_chan": "c"} if streamed else {}
    )
    out = create_mod._run_register(cfg={}, session_dir=tmp_path, timeout=30, **kwargs)
    assert out["outcome"] == "error"
    assert out["login_exhausted"] is True


# ───────────────────── real Postgres (self-skip) ──────────────────────────────


def _db_available() -> bool:
    try:
        from app.database import engine

        with engine.connect() as conn:
            conn.execute(sa.text("SELECT asik_login_paused_at FROM puskesmas LIMIT 1"))
        return True
    except sa.exc.SQLAlchemyError:
        return False


@pytest.fixture
def real_db():
    if not _db_available():
        pytest.skip("Postgres (migrated to 0044) not reachable")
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


@pytest.fixture
def client(real_db):
    app.dependency_overrides[get_db] = lambda: real_db
    yield TestClient(app)
    app.dependency_overrides.pop(get_db, None)


def _seed(db, **pk_over):
    pk = Puskesmas(name=f"uji-asik-{uuid.uuid4()}", asik_url="asik.example.id", **pk_over)
    db.add(pk)
    db.flush()
    user = User(full_name="Petugas Uji", username="petugas.uji", puskesmas_id=pk.id)
    db.add(user)
    db.flush()
    return pk.id, user.id


def _breaker_cols(db, pk_id):
    return db.execute(
        sa.select(
            Puskesmas.asik_login_failures, Puskesmas.asik_login_paused_at,
            Puskesmas.asik_login_pause_reason, Puskesmas.asik_cred_updated_by,
            Puskesmas.asik_cred_updated_at,
        ).where(Puskesmas.id == pk_id)
    ).one()


def _session_dir_with_file(pk_id) -> Path:
    d = scrape_mod._asik_session_dir(pk_id)
    (d / "state.json").write_text("{}")
    return d


def test_staff_set_and_clear_own_credential_db(client, real_db, sessions_root):
    pk_id, user_id = _seed(
        real_db, asik_login_failures=2, asik_login_paused_at=datetime.now(UTC),
        asik_login_pause_reason=breaker.PAUSE_REASON,
    )
    headers = _auth(user_id, "user")

    r = client.get(ME, headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["has_credential"] is False
    assert r.json()["paused_at"] is not None

    session_dir = _session_dir_with_file(pk_id)
    r = client.put(ME, headers=headers, json={"email": "nip-123456", "password": "Rahasia!9"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert "Rahasia!9" not in r.text and "nip-123456" not in r.text
    assert set(body) == {
        "puskesmas_id", "puskesmas_name", "has_credential", "updated_at", "updated_by",
        "login_failures", "paused_at", "pause_reason", "last_check",
    }
    assert body["last_check"] is None  # a save drops the last check, never runs one
    assert body["puskesmas_id"] == str(pk_id)
    assert body["has_credential"] is True
    assert body["updated_by"] == "Petugas Uji"
    assert body["updated_at"] is not None
    assert (body["login_failures"], body["paused_at"], body["pause_reason"]) == (0, None, None)
    assert not session_dir.exists()
    # Encrypted exactly like the admin route (same crud helper).
    obj = real_db.scalar(sa.select(Puskesmas).where(Puskesmas.id == pk_id))
    assert puskesmas_crud.get_cred_decrypted(obj, "asik") == {
        "email": "nip-123456", "password": "Rahasia!9",
    }

    r = client.get(ME, headers=headers)
    assert "Rahasia!9" not in r.text and "nip-123456" not in r.text

    session_dir = _session_dir_with_file(pk_id)
    r = client.delete(ME, headers=headers)
    assert r.status_code == 200, r.text
    assert r.json()["has_credential"] is False
    assert r.json()["updated_by"] == "Petugas Uji"
    assert not session_dir.exists()


@pytest.mark.parametrize(
    "payload", [{"email": "", "password": "x"}, {"email": "x", "password": ""},
                {"email": "   ", "password": "x"}, {"email": "x"}],
)
def test_staff_put_rejects_blank_fields_db(client, real_db, payload):
    _, user_id = _seed(real_db)
    r = client.put(ME, headers=_auth(user_id, "user"), json=payload)
    assert r.status_code == 422
    assert isinstance(r.json()["detail"], str)


def test_staff_without_live_puskesmas_gets_403_db(client, real_db):
    pk_id, user_id = _seed(real_db)
    real_db.execute(
        sa.update(Puskesmas).where(Puskesmas.id == pk_id).values(deleted_at=datetime.now(UTC))
    )
    real_db.flush()
    for method in ("get", "delete"):
        r = getattr(client, method)(ME, headers=_auth(user_id, "user"))
        assert r.status_code == 403
        assert r.json() == {"detail": "Akun tidak terhubung ke puskesmas."}
    # Unknown / soft-deleted user row → same refusal.
    r = client.get(ME, headers=_auth(uuid.uuid4(), "user"))
    assert r.status_code == 403


def _seed_admin(db) -> uuid.UUID:
    admin = Admin(
        email=f"admin-{uuid.uuid4().hex[:8]}@uji.test", password_hash="x",
        full_name="Admin Uji", scope="internal",
    )
    db.add(admin)
    db.flush()
    return admin.id


def test_admin_set_clear_audits_and_resets_breaker_db(client, real_db, sessions_root):
    pk_id, _ = _seed(
        real_db, asik_login_failures=3, asik_login_paused_at=datetime.now(UTC),
        asik_login_pause_reason="x",
    )
    admin_id = _seed_admin(real_db)
    email = real_db.scalar(sa.select(Admin.email).where(Admin.id == admin_id))
    headers = _auth(admin_id, "admin")

    session_dir = _session_dir_with_file(pk_id)
    r = client.put(
        f"/puskesmas/{pk_id}/credentials/asik", headers=headers,
        json={"email": "a", "password": "b"},
    )
    assert r.status_code == 204, r.text
    failures, paused, reason, by, at = _breaker_cols(real_db, pk_id)
    assert (failures, paused, reason, by) == (0, None, None, email)
    assert at is not None
    assert not session_dir.exists()

    real_db.execute(
        sa.update(Puskesmas).where(Puskesmas.id == pk_id).values(asik_login_failures=1)
    )
    session_dir = _session_dir_with_file(pk_id)
    r = client.delete(f"/puskesmas/{pk_id}/credentials/asik", headers=headers)
    assert r.status_code == 204
    assert _breaker_cols(real_db, pk_id)[0] == 0
    assert not session_dir.exists()

    detail = client.get(f"/puskesmas/{pk_id}", headers=headers).json()
    assert detail["asik_cred_updated_by"] == email
    assert detail["asik_login_failures"] == 0
    assert detail["asik_login_paused_at"] is None
    assert "asik_cred" not in detail


def test_epus_cred_set_does_not_touch_asik_audit_db(client, real_db, sessions_root):
    pk_id, _ = _seed(real_db, asik_login_failures=1)
    admin_id = _seed_admin(real_db)
    session_dir = _session_dir_with_file(pk_id)
    r = client.put(
        f"/puskesmas/{pk_id}/credentials/epus", headers=_auth(admin_id, "admin"),
        json={"email": "a", "password": "b"},
    )
    assert r.status_code == 204
    assert _breaker_cols(real_db, pk_id)[0] == 1
    assert _breaker_cols(real_db, pk_id)[3] is None
    assert session_dir.exists()


def test_breaker_counts_pauses_at_two_and_resets_db(client, real_db):
    pk_id, _ = _seed(real_db)
    assert breaker.record_login_exhausted(real_db, pk_id) is False
    assert _breaker_cols(real_db, pk_id)[:3] == (1, None, None)

    breaker.record_login_ok(real_db, pk_id)  # success resets the streak
    assert _breaker_cols(real_db, pk_id)[0] == 0

    assert breaker.record_login_exhausted(real_db, pk_id) is False
    assert breaker.record_login_exhausted(real_db, pk_id) is True
    failures, paused, reason, *_ = _breaker_cols(real_db, pk_id)
    assert failures == 2 and paused is not None and reason == breaker.PAUSE_REASON

    # A third exhausted run keeps the original pause time.
    assert breaker.record_login_exhausted(real_db, pk_id) is True
    assert _breaker_cols(real_db, pk_id)[1] == paused

    # A success does not lift a pause by itself.
    breaker.record_login_ok(real_db, pk_id)
    assert _breaker_cols(real_db, pk_id)[:2] == (0, paused)

    admin_id = _seed_admin(real_db)
    r = client.post(f"/puskesmas/{pk_id}/asik-login/resume", headers=_auth(admin_id, "admin"))
    assert r.status_code == 200, r.text
    assert (r.json()["paused_at"], r.json()["login_failures"]) == (None, 0)
    assert _breaker_cols(real_db, pk_id)[:3] == (0, None, None)

    r = client.post(f"/puskesmas/{uuid.uuid4()}/asik-login/resume", headers=_auth(admin_id, "admin"))
    assert r.status_code == 404


def test_breaker_set_on_soft_deleted_puskesmas_is_noop_db(real_db):
    pk_id, _ = _seed(real_db)
    real_db.execute(
        sa.update(Puskesmas).where(Puskesmas.id == pk_id).values(deleted_at=datetime.now(UTC))
    )
    assert breaker.record_login_exhausted(real_db, pk_id) is False
    assert breaker.resume(real_db, pk_id) is False


def _no_subprocess(*a, **k):
    raise AssertionError("ASIK subprocess launched while login is paused")


def test_paused_gate_prevents_asik_scrape_subprocess_db(real_db, monkeypatch):
    pk_id, _ = _seed(
        real_db, asik_login_paused_at=datetime.now(UTC), asik_login_pause_reason="uji jeda",
    )
    job = ScrapeJob(
        puskesmas_id=pk_id, kind=ScrapeKind.ASIK, date_filter="2026-12-01",
        triggered_by_id=pk_id, triggered_by_type=TriggererType.CRON,
        status=ScrapeStatus.PENDING,
    )
    real_db.add(job)
    real_db.flush()
    job_id = job.id
    monkeypatch.setattr(subprocess, "Popen", _no_subprocess)
    monkeypatch.setattr(scrape_mod, "SessionLocal", lambda: real_db)
    monkeypatch.setattr(scrape_mod.redis, "from_url", lambda *a, **k: FakeRedis())

    scrape_mod.run_scrape.run(str(job_id), "asik")

    status, msg = real_db.execute(
        sa.select(ScrapeJob.status, ScrapeJob.error_message).where(ScrapeJob.id == job_id)
    ).one()
    assert status == ScrapeStatus.FAILED
    assert msg == "Login ASIK dijeda: uji jeda"


def test_paused_gate_prevents_sync_subprocess_db(real_db, monkeypatch):
    pk_id, _ = _seed(real_db, asik_login_paused_at=datetime.now(UTC))
    patient = Patient(
        puskesmas_id=pk_id, nik="3201010101010001", nama="Uji", merged_data=b"x",
        match_status=MatchStatus.MATCHED, epus_tandai_ckg=False, is_ckg_sekolah=False,
        filter_date=date(2026, 12, 1),
    )
    real_db.add(patient)
    real_db.flush()
    job = SyncJob(
        puskesmas_id=pk_id, patient_id=patient.id, triggered_by_id=pk_id,
        triggered_by_type=TriggererType.CRON, status=SyncStatus.PENDING,
    )
    real_db.add(job)
    real_db.flush()
    job_id = job.id
    monkeypatch.setattr(subprocess, "Popen", _no_subprocess)
    monkeypatch.setattr(sync_mod, "SessionLocal", lambda: real_db)
    monkeypatch.setattr(sync_mod.redis, "from_url", lambda *a, **k: FakeRedis())

    sync_mod.run_sync.run(str(job_id))

    status, msg = real_db.execute(
        sa.select(SyncJob.status, SyncJob.error_message).where(SyncJob.id == job_id)
    ).one()
    assert status == SyncStatus.FAILED
    assert msg == f"Login ASIK dijeda: {breaker.PAUSE_REASON}"


def test_paused_gate_in_cron_advance_fails_asik_step_without_enqueue_db(real_db, monkeypatch):
    from app.models.cron_config import CronSourceScope
    from app.models.cron_run import CronRun, CronRunStatus, CronStep
    from app.tasks import cron as cron_mod

    pk_id, _ = _seed(
        real_db, asik_login_paused_at=datetime.now(UTC), asik_login_pause_reason="uji jeda",
    )
    run = CronRun(
        puskesmas_id=pk_id, target_date=date(2026, 12, 1),
        source_scope=CronSourceScope.ASIK_ONLY, status=CronRunStatus.PENDING,
    )
    real_db.add(run)
    real_db.flush()
    run_id = run.id

    def _no_enqueue(*a, **k):
        raise AssertionError("ASIK step enqueued while login is paused")

    monkeypatch.setattr(cron_mod, "SessionLocal", lambda: real_db)
    monkeypatch.setattr(cron_mod, "_redis", lambda: FakeRedis())
    monkeypatch.setattr(cron_mod, "_create_child_job", _no_enqueue)
    monkeypatch.setattr(cron_mod, "_dispatch_child", _no_enqueue)

    cron_mod.advance.run(str(run_id), CronStep.ASIK.value)

    status, step, msg = real_db.execute(
        sa.select(CronRun.status, CronRun.failed_step, CronRun.error_message)
        .where(CronRun.id == run_id)
    ).one()
    assert (status, step, msg) == (
        CronRunStatus.FAILED, CronStep.ASIK, "Login ASIK dijeda: uji jeda",
    )


@pytest.mark.parametrize("step", ["asik", "sync", "create"])
def test_cron_advance_without_asik_credential_fails_at_once_db(real_db, monkeypatch, step):
    """No stored ASIK credential: an ASIK-login step fails the run immediately
    (no child job, no retries), with the marker the sync-reason mapping knows."""
    from app.models.cron_config import CronSourceScope
    from app.models.cron_run import CronRun, CronRunStatus, CronStep
    from app.services.sync_failure_reason import CRED_NOT_SET_MARKER
    from app.tasks import cron as cron_mod

    pk_id, _ = _seed(real_db)  # no asik_cred
    run = CronRun(
        puskesmas_id=pk_id, target_date=date(2026, 12, 1),
        source_scope=CronSourceScope.ASIK_ONLY, status=CronRunStatus.RUNNING,
    )
    real_db.add(run)
    real_db.flush()
    run_id = run.id

    def _no_enqueue(*a, **k):
        raise AssertionError("ASIK step enqueued / retried without a credential")

    monkeypatch.setattr(cron_mod, "SessionLocal", lambda: real_db)
    monkeypatch.setattr(cron_mod, "_redis", lambda: FakeRedis())
    monkeypatch.setattr(cron_mod, "_previous_step_failed", lambda *a, **k: None)
    monkeypatch.setattr(cron_mod, "_create_child_job", _no_enqueue)
    monkeypatch.setattr(cron_mod, "_dispatch_child", _no_enqueue)
    monkeypatch.setattr(cron_mod.handle_failure, "apply_async", _no_enqueue)

    cron_mod.advance.run(str(run_id), step)

    status, failed, msg = real_db.execute(
        sa.select(CronRun.status, CronRun.failed_step, CronRun.error_message)
        .where(CronRun.id == run_id)
    ).one()
    assert (status, failed, msg) == (CronRunStatus.FAILED, CronStep(step), CRED_NOT_SET_MARKER)

    # With a credential the gate lets the step through (to the stubbed dispatch).
    real_db.execute(sa.update(Puskesmas).where(Puskesmas.id == pk_id).values(
        asik_cred=breaker_cred()))
    run2 = CronRun(
        puskesmas_id=pk_id, target_date=date(2026, 12, 2),
        source_scope=CronSourceScope.ASIK_ONLY, status=CronRunStatus.RUNNING,
    )
    real_db.add(run2)
    real_db.flush()
    dispatched = []
    monkeypatch.setattr(cron_mod, "_create_child_job", lambda *a, **k: None)
    monkeypatch.setattr(cron_mod, "_dispatch_child", lambda *a, **k: dispatched.append(a))
    cron_mod.advance.run(str(run2.id), step)
    assert len(dispatched) == 1


def test_staff_soft_deleted_user_is_refused_db(client, real_db):
    _, user_id = _seed(real_db)
    real_db.execute(
        sa.update(User).where(User.id == user_id).values(deleted_at=datetime.now(UTC))
    )
    real_db.flush()
    r = client.put(ME, headers=_auth(user_id, "user"), json={"email": "a", "password": "b"})
    assert r.status_code == 403


def test_asik_scrape_exhausted_login_counts_on_breaker_db(real_db, monkeypatch, sessions_root):
    pk_id, _ = _seed(real_db)
    real_db.execute(
        sa.update(Puskesmas).where(Puskesmas.id == pk_id).values(
            asik_cred=breaker_cred(), asik_login_failures=1,
        )
    )
    job = ScrapeJob(
        puskesmas_id=pk_id, kind=ScrapeKind.ASIK, date_filter="2026-12-01",
        triggered_by_id=pk_id, triggered_by_type=TriggererType.CRON,
        status=ScrapeStatus.PENDING,
    )
    real_db.add(job)
    real_db.flush()
    job_id = job.id
    monkeypatch.setattr(
        subprocess, "Popen",
        lambda *a, **k: FakePopen(["CAPTCHA attempt 20/20", "ASIK_LOGIN_EXHAUSTED"], 1),
    )
    monkeypatch.setattr(scrape_mod, "ResourceSampler", FakeSampler)
    monkeypatch.setattr(scrape_mod, "_build_captcha_solver", lambda db: {})
    monkeypatch.setattr(scrape_mod, "SessionLocal", lambda: real_db)
    monkeypatch.setattr(scrape_mod.redis, "from_url", lambda *a, **k: FakeRedis())

    scrape_mod.run_scrape.run(str(job_id), "asik")

    assert real_db.scalar(sa.select(ScrapeJob.status).where(ScrapeJob.id == job_id)) == (
        ScrapeStatus.FAILED
    )
    failures, paused, reason, *_ = _breaker_cols(real_db, pk_id)
    assert (failures, reason) == (2, breaker.PAUSE_REASON) and paused is not None


def breaker_cred() -> bytes:
    from app.core.security import encrypt_cred

    return encrypt_cred({"email": "x", "password": "y"})


def test_create_batch_refuses_when_paused_db(real_db):
    pk_id, _ = _seed(real_db, asik_login_paused_at=datetime.now(UTC))
    with pytest.raises(RuntimeError, match="^Login ASIK dijeda: "):
        create_mod.create_batch(real_db, pk_id, limit=1)


def test_create_one_patient_reports_exhausted_login(monkeypatch):
    calls = SimpleNamespace(failed=[], exhausted=[])
    monkeypatch.setattr(
        create_mod, "_run_register",
        lambda **k: {"outcome": "error", "error": "register exited 1", "login_exhausted": True},
    )
    monkeypatch.setattr(create_mod, "_build_step2", lambda *a: {"alamat": "x"})
    monkeypatch.setattr(create_mod, "_build_register_config", lambda **k: {})
    monkeypatch.setattr(create_mod, "_asik_session_dir", lambda pid: Path("/nonexistent"))
    monkeypatch.setattr(
        create_mod, "sync_job_crud",
        SimpleNamespace(
            mark_running=lambda *a, **k: None,
            mark_failed=lambda db, job, msg, *a, **k: calls.failed.append(msg),
        ),
    )
    monkeypatch.setattr(
        breaker, "record_login_exhausted",
        lambda db, pid: calls.exhausted.append(pid) or True,
    )
    pk = SimpleNamespace(id=uuid.uuid4())
    out = create_mod.create_one_patient(
        SimpleNamespace(commit=lambda: None, rollback=lambda: None),
        job=SimpleNamespace(id=uuid.uuid4()),
        patient=SimpleNamespace(
            nik="3201014101900001", birth_date=date(1990, 1, 1), filter_date=date(2026, 12, 1),
        ),
        simpus={"pasien": {"alamat": "Jl. Uji", "status": "menikah"}},
            puskesmas=pk, base_url="https://asik.example.id", creds={},
        captcha_solver={}, headless=True, redis_client=FakeRedis(), cancel_key_str="c",
    )
    assert out == ("login_exhausted", "failed")
    assert calls.exhausted == [pk.id]
    assert calls.failed and calls.failed[0].startswith("login_exhausted:")
