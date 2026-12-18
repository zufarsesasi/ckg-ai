"""Petugas "Cek kredensial" (POST /me/puskesmas/asik-credential/check, the
``asik_cred.check`` task, app/services/asik_cred_check.py).

Offline: scraper<->backend marker contract, verdict mapping, auth refusals.
``*_db`` tests: a real migrated Postgres inside a rolled-back transaction plus
a Redis at REDIS_URL (both self-skip when unreachable). The scraper subprocess
and Celery are always faked: nothing here talks to ASIK. The end-to-end run of
the real scraper against a FAKE ASIK is scrapers/asik/tests/test_login_only_e2e.py.
"""

import json
import subprocess
import threading
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from app.api import deps
from app.api.deps import get_db
from app.api.routes import me as me_routes
from app.core.rate_limit import redis_client
from app.core.security import create_access_token, encrypt_cred
from app.crud import puskesmas as puskesmas_crud
from app.main import app
from app.models.cron_run import CronRun, CronRunStatus, CronStep
from app.models.patient import MatchStatus, Patient
from app.models.puskesmas import Puskesmas
from app.models.scrape_job import ScrapeJob, ScrapeKind, ScrapeStatus, TriggererType
from app.models.sync_job import SyncJob, SyncStatus
from app.models.user import User
from app.schemas.puskesmas import CredIn
from app.services import asik_cred_check as check
from app.services import asik_login_breaker as breaker
from app.tasks import asik_cred as task_mod
from app.tasks import scrape as scrape_mod

ME = "/me/puskesmas/asik-credential"
CHECK = f"{ME}/check"
STREAM = f"{ME}/check/stream"
REPO = Path(__file__).resolve().parents[2]


@pytest.fixture(autouse=True)
def _no_revocation(monkeypatch):
    monkeypatch.setattr(deps, "is_revoked", lambda payload: False)


def _token(sub: uuid.UUID, typ: str) -> str:
    return create_access_token(sub, typ)


def _auth(sub: uuid.UUID, typ: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {_token(sub, typ)}"}


# ───────────────────────────── offline ────────────────────────────────────────


def test_scraper_prints_the_markers_the_check_parses():
    # §12.3: a rename on either side would silently turn every verdict "failed".
    scraper = (REPO / "scrapers/asik/scraper.py").read_text()
    auth = (REPO / "scrapers/asik/helpers/auth.py").read_text()
    assert f'LOGIN_OK_MARKER = "{check.LOGIN_OK_MARKER}"' in scraper
    assert "print(LOGIN_OK_MARKER, flush=True)" in scraper
    assert '"--login-only"' in scraper
    # The wrong-credentials marker sits in the credentials branch, right before
    # the breaker's EXHAUSTED marker and the raise.
    wrong = f'print("{check.WRONG_CREDENTIALS_MARKER}", flush=True)'
    assert auth.count(wrong) == 1
    i = auth.index(wrong)
    assert 'if kind == "credentials":' in auth[i - 600:i]
    assert auth[i:i + 200].count(f'print("{breaker.LOGIN_EXHAUSTED_MARKER}", flush=True)') == 1


@pytest.mark.parametrize(("code", "lines", "timed_out", "status", "message"), [
    (0, ["Login successful!", "ASIK_LOGIN_OK"], False, check.OK, check.MSG_OK),
    (1, ["ASIK_LOGIN_MODAL: Belum berhasil masuk Email atau kata sandi Anda salah.",
         "ASIK_LOGIN_WRONG_CREDENTIALS", "ASIK_LOGIN_EXHAUSTED", "Traceback"],
     False, check.WRONG_CREDENTIALS, check.MSG_WRONG),
    # 20 failed captchas also print EXHAUSTED — that is NOT a wrong password
    (1, ["CAPTCHA attempt 20/20", "ASIK_LOGIN_EXHAUSTED"], False, check.FAILED, check.MSG_CAPTCHA),
    (1, ["captcha_local.CaptchaSolverUnavailable: no solver"], False, check.FAILED, check.MSG_SOLVER),
    (1, ["net::ERR_NAME_NOT_RESOLVED"], False, check.FAILED, check.MSG_FAILED),
    (0, ["no marker"], False, check.FAILED, check.MSG_FAILED),
    (1, ["ASIK_LOGIN_OK"], False, check.FAILED, check.MSG_FAILED),  # OK needs exit 0
    (None, ["CAPTCHA attempt 3/20"], True, check.FAILED, check.MSG_TIMEOUT),
])
def test_verdict_mapping(code, lines, timed_out, status, message):
    assert check.classify(code, "\n".join(lines), timed_out) == (status, message)
    if status == check.FAILED:
        assert "belum berarti kredensial salah" in message


def test_rate_limit_message_says_why_and_rounds_minutes_up():
    why = "Pengecekan dibatasi sekali per 5 menit untuk mencegah akun ASIK terkunci. "
    assert check.msg_rate_limited(300) == why + "Coba lagi dalam 5 menit."
    assert check.msg_rate_limited(61) == why + "Coba lagi dalam 2 menit."
    assert check.msg_rate_limited(5) == why + "Coba lagi dalam 1 menit."


def test_admin_token_refused_on_check_routes():
    client = TestClient(app)
    admin = uuid.uuid4()
    r = client.post(CHECK, headers=_auth(admin, "admin"))
    assert (r.status_code, r.json()) == (403, {"detail": "User token required"})
    r = client.get(STREAM, params={"token": _token(admin, "admin")})
    assert (r.status_code, r.json()) == (403, {"detail": "User token required"})


# ───────────────────── real Postgres + Redis (self-skip) ──────────────────────


def _db_available() -> bool:
    try:
        from app.database import engine

        with engine.connect() as conn:
            conn.execute(sa.text("SELECT asik_login_paused_at FROM puskesmas LIMIT 1"))
        return True
    except sa.exc.SQLAlchemyError:
        return False


def _redis_available() -> bool:
    try:
        return bool(redis_client().ping())
    except Exception:  # noqa: BLE001 — any failure = skip
        return False


class _NoClose:
    """The task closes its session; keep the test's transaction alive."""

    def __init__(self, db):
        self._db = db

    def close(self):
        pass

    def __getattr__(self, name):
        return getattr(self._db, name)


@pytest.fixture
def real_db():
    if not _db_available():
        pytest.skip("Postgres (migrated) not reachable")
    if not _redis_available():
        pytest.skip("Redis not reachable")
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
def seeded(real_db):
    """Factory: a puskesmas + its petugas; the puskesmas' Redis keys are
    removed afterwards (only these keys — never a flush)."""
    made: list[uuid.UUID] = []

    def _make(cred: bool = True, **over):
        pk = Puskesmas(
            name=f"uji-cek-{uuid.uuid4()}", asik_url="asik.example.id",
            asik_cred=encrypt_cred({"email": "a@b.id", "password": "rahasia"}) if cred else None,
            **over,
        )
        real_db.add(pk)
        real_db.flush()
        user = User(full_name="Petugas Uji", username=f"p-{uuid.uuid4()}", puskesmas_id=pk.id)
        real_db.add(user)
        real_db.commit()  # releases the savepoint only; the outer trans rolls back
        made.append(pk.id)
        return pk.id, user.id

    yield _make
    rc = redis_client()
    for pk_id in made:
        rc.delete(check.state_key(pk_id), check.rate_key(pk_id))


@pytest.fixture
def client(real_db):
    app.dependency_overrides[get_db] = lambda: real_db
    yield TestClient(app)
    app.dependency_overrides.pop(get_db, None)


@pytest.fixture
def sent(monkeypatch):
    calls: list[tuple[str, list, dict]] = []
    monkeypatch.setattr(
        me_routes.celery_app, "send_task",
        lambda name, args=None, **kw: calls.append((name, args, kw)),
    )
    return calls


@pytest.fixture
def sessions_root(tmp_path, monkeypatch):
    root = tmp_path / "sessions"
    monkeypatch.setattr(scrape_mod.settings, "SCRAPER_SESSIONS_ROOT", str(root))
    return root


def _state(pk_id):
    return check.parse_state(redis_client().get(check.state_key(pk_id)))


def test_check_refused_without_credential_db(client, seeded, sent):
    pk_id, user_id = seeded(cred=False)
    r = client.post(CHECK, headers=_auth(user_id, "user"))
    assert (r.status_code, r.json()) == (409, {"detail": check.MSG_NO_CRED})
    assert sent == []
    assert redis_client().get(check.rate_key(pk_id)) is None  # refusal burns no slot


def test_check_refused_while_paused_db(client, seeded, sent):
    pk_id, user_id = seeded(asik_login_paused_at=datetime.now(UTC), asik_login_failures=2)
    r = client.post(CHECK, headers=_auth(user_id, "user"))
    assert (r.status_code, r.json()) == (409, {"detail": check.MSG_PAUSED})
    assert sent == []
    assert redis_client().get(check.rate_key(pk_id)) is None


def test_check_starts_then_running_then_rate_limited_db(client, seeded, sent):
    pk_id, user_id = seeded()
    r = client.post(CHECK, headers=_auth(user_id, "user"))
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["last_check"]["status"] == "running"
    assert body["last_check"]["checked_by"] == "Petugas Uji"
    assert "check_id" not in body["last_check"]
    # Enqueued once, for the caller's own puskesmas, with an expiry.
    assert len(sent) == 1
    name, args, kw = sent[0]
    assert name == "asik_cred.check" and args[0] == str(pk_id)
    assert args[1] == _state(pk_id)["check_id"]
    assert kw["expires"] == check.TASK_EXPIRES_SECONDS
    ttl = redis_client().ttl(check.state_key(pk_id))
    assert 0 < ttl <= check.RUNNING_TTL_SECONDS

    r = client.post(CHECK, headers=_auth(user_id, "user"))
    assert (r.status_code, r.json()) == (409, {"detail": check.MSG_ALREADY_RUNNING})

    # The verdict arrives; a new check inside the 5-minute window → 429.
    assert check.finish(redis_client(), pk_id, {**_state(pk_id), "status": "ok", "message": "x"})
    r = client.post(CHECK, headers=_auth(user_id, "user"))
    assert r.status_code == 429
    assert r.json()["detail"].startswith(
        "Pengecekan dibatasi sekali per 5 menit untuk mencegah akun ASIK terkunci. Coba lagi dalam "
    )
    assert len(sent) == 1

    # GET status exposes the last verdict.
    got = client.get(ME, headers=_auth(user_id, "user")).json()
    assert got["last_check"]["status"] == "ok"


def test_check_is_scoped_to_the_callers_puskesmas_db(client, seeded, sent):
    pk_a, user_a = seeded()
    pk_b, user_b = seeded()
    assert client.post(CHECK, headers=_auth(user_a, "user")).status_code == 200
    assert [a[0] for _, a, _ in sent] == [str(pk_a)]
    assert _state(pk_b) is None
    assert client.get(ME, headers=_auth(user_b, "user")).json()["last_check"] is None
    # B is not rate-limited by A's check.
    assert client.post(CHECK, headers=_auth(user_b, "user")).status_code == 200
    assert [a[0] for _, a, _ in sent] == [str(pk_a), str(pk_b)]


def _add_job(db, pk_id, what: str, status: str = "running", deleted: bool = False):
    """One ASIK-ish job row for pk_id. what: scrape_asik | scrape_epus | sync |
    cron_<step>."""
    deleted_at = datetime.now(UTC) if deleted else None
    if what.startswith("scrape_"):
        row = ScrapeJob(
            puskesmas_id=pk_id, kind=ScrapeKind(what.removeprefix("scrape_")),
            date_filter="2026-12-01", triggered_by_id=pk_id,
            triggered_by_type=TriggererType.CRON, status=ScrapeStatus(status),
            deleted_at=deleted_at,
        )
    elif what == "sync":  # manual sync and ASIK create are both SyncJobs
        patient = Patient(
            puskesmas_id=pk_id, nik="3201010101010001", nama="Uji", merged_data=b"x",
            match_status=MatchStatus.MATCHED, epus_tandai_ckg=False, is_ckg_sekolah=False,
            filter_date=datetime(2026, 12, 1).date(),
        )
        db.add(patient)
        db.flush()
        row = SyncJob(
            puskesmas_id=pk_id, patient_id=patient.id, triggered_by_id=pk_id,
            triggered_by_type=TriggererType.CRON, status=SyncStatus(status),
            deleted_at=deleted_at,
        )
    else:
        row = CronRun(
            puskesmas_id=pk_id, target_date=datetime(2026, 12, 1).date(),
            status=CronRunStatus(status), current_step=CronStep(what.removeprefix("cron_")),
            deleted_at=deleted_at,
        )
    db.add(row)
    db.commit()


@pytest.mark.parametrize("what", ["scrape_asik", "sync", "cron_asik", "cron_sync", "cron_create"])
@pytest.mark.parametrize("status", ["pending", "running"])
def test_check_refused_while_asik_job_runs_db(client, real_db, seeded, sent, what, status):
    pk_id, user_id = seeded()
    _add_job(real_db, pk_id, what, status)
    r = client.post(CHECK, headers=_auth(user_id, "user"))
    assert (r.status_code, r.json()) == (409, {"detail": check.MSG_ASIK_BUSY})
    assert sent == []
    assert redis_client().get(check.rate_key(pk_id)) is None  # slot not consumed


@pytest.mark.parametrize(("what", "status", "deleted"), [
    ("scrape_asik", "success", False),
    ("scrape_asik", "running", True),  # soft-deleted
    ("scrape_epus", "running", False),  # not ASIK
    ("sync", "failed", False),
    ("sync", "running", True),
    ("cron_merge", "running", False),  # cron at a non-ASIK step
    ("cron_simpus", "pending", False),
    ("cron_sync", "success", False),
    ("cron_create", "running", True),
])
def test_finished_or_unrelated_jobs_do_not_block_db(
    client, real_db, seeded, sent, what, status, deleted,
):
    pk_id, user_id = seeded()
    _add_job(real_db, pk_id, what, status, deleted)
    assert client.post(CHECK, headers=_auth(user_id, "user")).status_code == 200


def test_another_puskesmas_job_does_not_block_db(client, real_db, seeded, sent):
    _, user_a = seeded()
    pk_b, _ = seeded()
    _add_job(real_db, pk_b, "scrape_asik")
    assert client.post(CHECK, headers=_auth(user_a, "user")).status_code == 200
    assert check.asik_job_running(real_db, pk_b) is True


def test_asik_busy_check_is_one_query_db(real_db, seeded):
    pk_id, _ = seeded()
    from app.database import engine

    seen: list[str] = []

    def count(conn, cursor, statement, *a):
        if statement.lstrip().upper().startswith("SELECT"):  # not the test's SAVEPOINTs
            seen.append(statement)

    sa.event.listen(engine, "before_cursor_execute", count)
    try:
        check.asik_job_running(real_db, pk_id)
    finally:
        sa.event.remove(engine, "before_cursor_execute", count)
    assert len(seen) == 1
    assert seen[0].count("deleted_at IS NULL") == 3  # soft-delete on every EXISTS
    assert "SELECT *" not in seen[0]


def test_enqueue_failure_releases_the_slot_db(client, seeded, monkeypatch):
    pk_id, user_id = seeded()

    def boom(*a, **k):
        raise ConnectionError("broker down")

    monkeypatch.setattr(me_routes.celery_app, "send_task", boom)
    r = client.post(CHECK, headers=_auth(user_id, "user"))
    assert r.status_code == 503
    assert _state(pk_id) is None
    assert redis_client().get(check.rate_key(pk_id)) is None


@pytest.mark.parametrize("how", ["staff_put", "staff_delete", "admin_crud"])
def test_credential_change_drops_the_last_verdict_db(client, real_db, seeded, sent, sessions_root, how):
    pk_id, user_id = seeded()
    assert client.post(CHECK, headers=_auth(user_id, "user")).status_code == 200
    assert check.finish(redis_client(), pk_id, {**_state(pk_id), "status": "wrong_credentials",
                                                 "message": check.MSG_WRONG})
    assert client.get(ME, headers=_auth(user_id, "user")).json()["last_check"] is not None
    if how == "staff_put":
        r = client.put(ME, headers=_auth(user_id, "user"), json={"email": "n@b.id", "password": "baru"})
        assert r.status_code == 200 and r.json()["last_check"] is None
    elif how == "staff_delete":
        r = client.delete(ME, headers=_auth(user_id, "user"))
        assert r.status_code == 200 and r.json()["last_check"] is None
    else:
        obj = real_db.get(Puskesmas, pk_id)
        puskesmas_crud.set_cred(real_db, obj, "asik", CredIn(email="n@b.id", password="b"),
                                updated_by="admin")
    assert _state(pk_id) is None


# ───────────────────────────── the task ───────────────────────────────────────


class FakePopen:
    def __init__(self, lines, returncode, hang=False):
        self.out = "".join(f"{ln}\n" for ln in lines)
        self.returncode = returncode
        self.hang = hang
        self.killed = False
        self.cmd = None
        self.kwargs = None

    def communicate(self, timeout=None):
        if self.hang and not self.killed:
            raise subprocess.TimeoutExpired("scraper.py", timeout)
        return self.out, None

    def kill(self):
        self.killed = True
        self.returncode = -9


def _fake_popen(monkeypatch, lines, returncode, hang=False, on_run=None):
    made: list[FakePopen] = []

    def factory(cmd, **kwargs):
        p = FakePopen(lines, returncode, hang)
        p.cmd, p.kwargs = cmd, kwargs
        cfg = json.loads(Path(kwargs["env"]["SCRAPER_CONFIG"]).read_text())
        p.cfg = cfg
        if on_run:
            on_run()
        made.append(p)
        return p

    monkeypatch.setattr(subprocess, "Popen", factory)
    return made


@pytest.fixture
def run_task(real_db, monkeypatch, sessions_root):
    monkeypatch.setattr(task_mod, "SessionLocal", lambda: _NoClose(real_db))
    monkeypatch.setattr(task_mod, "_build_config", lambda *a, **k: {
        "base_url": "https://asik.example.id", "credentials": {"username": "a@b.id",
                                                               "password": "rahasia"},
        "captcha_solver": {"type": "local"},
    })

    def _run(pk_id):
        check_id = uuid.uuid4().hex
        redis_client().set(check.state_key(pk_id), json.dumps({
            "check_id": check_id, "status": "running", "message": check.MSG_RUNNING,
            "checked_at": check.now_iso(), "checked_by": "Petugas Uji",
        }), ex=60)
        result = task_mod.run_check.run(str(pk_id), check_id, "Petugas Uji")
        return result, _state(pk_id)

    return _run


def _failures(db, pk_id):
    return db.scalar(sa.select(Puskesmas.asik_login_failures).where(Puskesmas.id == pk_id))


def test_task_ok_resets_counter_and_runs_login_only_db(real_db, seeded, run_task, monkeypatch, caplog):
    pk_id, _ = seeded(asik_login_failures=1)
    made = _fake_popen(monkeypatch, ["Login successful!", "ASIK_LOGIN_OK"], 0)
    result, state = run_task(pk_id)
    assert result == check.OK
    assert (state["status"], state["message"]) == (check.OK, check.MSG_OK)
    assert _failures(real_db, pk_id) == 0
    (p,) = made
    assert p.cmd[-3:] == ["scraper.py", "--login-only", "--headless"]
    assert Path(p.kwargs["cwd"]).name == "asik"
    assert p.kwargs["env"]["SCRAPER_SESSION_DIR"] == str(scrape_mod._asik_session_path(pk_id))
    assert "rahasia" not in " ".join(p.cmd) and "rahasia" not in caplog.text
    assert redis_client().ttl(check.state_key(pk_id)) > 3600


@pytest.mark.parametrize(("lines", "status"), [
    (["ASIK_LOGIN_MODAL: Email atau kata sandi Anda salah", "ASIK_LOGIN_WRONG_CREDENTIALS",
      "ASIK_LOGIN_EXHAUSTED"], check.WRONG_CREDENTIALS),
    (["CAPTCHA attempt 20/20", "ASIK_LOGIN_EXHAUSTED"], check.FAILED),
    (["Traceback: boom"], check.FAILED),
])
def test_task_failure_never_bumps_breaker_db(real_db, seeded, run_task, monkeypatch, lines, status):
    pk_id, _ = seeded(asik_login_failures=1)
    _fake_popen(monkeypatch, lines, 1)
    result, state = run_task(pk_id)
    assert result == status == state["status"]
    assert _failures(real_db, pk_id) == 1
    assert real_db.scalar(
        sa.select(Puskesmas.asik_login_paused_at).where(Puskesmas.id == pk_id)
    ) is None


def test_task_never_logs_the_credential_db(real_db, seeded, run_task, monkeypatch, caplog):
    pk_id, _ = seeded()
    _fake_popen(monkeypatch, [
        "Error: locator.fill: Timeout", '  - fill("rahasia")', '  - fill("a@b.id")', "boom",
    ], 1)
    caplog.set_level("INFO", logger=task_mod.log.name)
    result, _ = run_task(pk_id)
    assert result == check.FAILED
    assert "boom" in caplog.text  # the tail is logged...
    assert "rahasia" not in caplog.text and "a@b.id" not in caplog.text  # ...redacted


def test_task_registered_under_the_name_the_route_sends():
    # Worker import order: celery_app, then its include list.
    import importlib

    from app.celery_app import celery_app

    for mod in celery_app.conf.include:
        importlib.import_module(mod)
    assert "asik_cred.check" in celery_app.tasks
    assert task_mod.run_check.name == "asik_cred.check"


def test_task_timeout_kills_subprocess_db(real_db, seeded, run_task, monkeypatch):
    pk_id, _ = seeded()
    made = _fake_popen(monkeypatch, ["CAPTCHA attempt 2/20"], None, hang=True)
    result, state = run_task(pk_id)
    assert result == check.FAILED
    assert state["message"] == check.MSG_TIMEOUT
    assert made[0].killed


def test_task_skips_login_when_check_no_longer_current_db(real_db, seeded, monkeypatch, sessions_root):
    pk_id, _ = seeded()
    made = _fake_popen(monkeypatch, ["ASIK_LOGIN_OK"], 0)
    # the credential changed while queued: state dropped before the task runs
    assert task_mod.run_check.run(str(pk_id), uuid.uuid4().hex, "x") == "stale"
    assert made == []
    assert _state(pk_id) is None


def test_task_refuses_when_paused_without_browser_db(real_db, seeded, run_task, monkeypatch):
    pk_id, _ = seeded(asik_login_paused_at=datetime.now(UTC))
    made = _fake_popen(monkeypatch, ["ASIK_LOGIN_OK"], 0)
    result, state = run_task(pk_id)
    assert result == check.FAILED and state["message"] == check.MSG_PAUSED
    assert made == []


def test_task_credential_changed_mid_check_drops_session_and_verdict_db(
    real_db, seeded, run_task, monkeypatch, sessions_root,
):
    pk_id, _ = seeded()
    session_dir = scrape_mod._asik_session_dir(pk_id)

    def credential_replaced():
        (session_dir / "playwright_state.json").write_text("{}")  # saved by the run
        check.forget(redis_client(), pk_id)  # what _write_cred does

    _fake_popen(monkeypatch, ["ASIK_LOGIN_OK"], 0, on_run=credential_replaced)
    result, state = run_task(pk_id)
    assert result == check.OK
    assert state is None  # no verdict about the old credential
    assert not session_dir.exists()  # old credential's session dropped


# ───────────────────────────── SSE stream ─────────────────────────────────────


def _events(body: str) -> list:
    out = []
    for block in body.split("\n\n"):
        lines = block.strip().splitlines()
        if lines and lines[0] == "event: state":
            out.append(json.loads(lines[1].removeprefix("data: ")))
    return out


def test_stream_sends_null_when_never_checked_db(client, seeded):
    _, user_id = seeded()
    r = client.get(STREAM, params={"token": _token(user_id, "user")})
    assert r.status_code == 200
    assert _events(r.text) == [None]


def test_stream_running_then_verdict_db(client, seeded, sent):
    pk_id, user_id = seeded()
    assert client.post(CHECK, headers=_auth(user_id, "user")).status_code == 200
    running = _state(pk_id)

    def verdict_later():
        time.sleep(0.8)
        check.finish(redis_client(), pk_id, {**running, "status": "wrong_credentials",
                                             "message": check.MSG_WRONG,
                                             "checked_at": check.now_iso()})

    t = threading.Thread(target=verdict_later)
    t.start()
    with client.stream("GET", STREAM, params={"token": _token(user_id, "user")}) as r:
        body = "".join(r.iter_text())
    t.join()
    events = _events(body)
    assert [e["status"] for e in events] == ["running", "wrong_credentials"]
    assert events[-1]["message"] == check.MSG_WRONG
    assert all("check_id" not in e for e in events)


def test_stream_terminal_state_closes_at_once_db(client, seeded, sent):
    pk_id, user_id = seeded()
    assert client.post(CHECK, headers=_auth(user_id, "user")).status_code == 200
    check.finish(redis_client(), pk_id, {**_state(pk_id), "status": "ok", "message": check.MSG_OK})
    r = client.get(STREAM, params={"token": _token(user_id, "user")})
    assert [e["status"] for e in _events(r.text)] == ["ok"]


def test_drain_helper_untouched_by_check():
    # The check never routes scraper output through scrape's drain (which feeds
    # the breaker and the job log channel).
    src = (REPO / "backend/app/tasks/asik_cred.py").read_text()
    assert "_drain_to_redis" not in src
    assert "record_login_exhausted" not in src
