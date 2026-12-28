"""Deploy drain (app/core/worker_drain.py): a worker shutting down flags Redis,
the cron SYNC / CREATE batches stop before their next patient and replace
themselves with a task for the patients they did not reach — keeping the cron
chain's link / link_error — and the resumed task does not re-count the run's
total. No browser, no ASIK. The DB-backed tests self-skip without Postgres.
"""

from __future__ import annotations

import uuid
from datetime import date
from types import SimpleNamespace

import pytest
import sqlalchemy as sa
from celery.exceptions import Ignore

from app import celery_app as celery_module
from app.config import settings
from app.core import worker_drain
from app.core.security import encrypt_json
from app.database import SessionLocal, engine
from app.models.cron_config import CronSyncMode
from app.models.cron_run import CronRun
from app.models.patient import MatchStatus, Patient
from app.models.puskesmas import Puskesmas
from app.tasks import create_patient as cp
from app.tasks import cron as cron_tasks
from app.tasks import sync as sync_tasks


class FakeRedis:
    def __init__(self) -> None:
        self.store: dict[str, str] = {}

    def get(self, key):
        return self.store.get(key)

    def set(self, key, value, ex=None):
        self.store[key] = value

    def delete(self, key):
        self.store.pop(key, None)


class BrokenRedis:
    def get(self, key):
        raise ConnectionError("redis down")


# --- the flag ----------------------------------------------------------------


def test_shutdown_sets_the_flag_and_ready_clears_it(monkeypatch):
    rc = FakeRedis()
    monkeypatch.setattr(celery_module.redis, "from_url", lambda *_a, **_k: rc)

    celery_module._start_drain(sig="SIGTERM", how="Warm")
    assert worker_drain.is_draining(rc)

    celery_module._clear_drain()
    assert not worker_drain.is_draining(rc)


def test_handlers_are_connected_to_the_worker_signals():
    from celery.signals import worker_ready, worker_shutting_down

    assert celery_module._start_drain in [r() for _, r in worker_shutting_down.receivers]
    assert celery_module._clear_drain in [r() for _, r in worker_ready.receivers]


def test_redis_down_never_drains():
    assert worker_drain.is_draining(BrokenRedis()) is False


# --- Task.replace keeps the cron chain --------------------------------------


def test_replace_keeps_link_and_link_error(monkeypatch):
    """The cron chain hangs on the batch's link (cron.advance next step) and
    link_error (cron.handle_failure). A replacement that dropped them would
    leave the run 'running' forever; one that fired them would advance the run
    with patients still unsynced. Pins Celery's behaviour for both batches."""
    sent = []
    monkeypatch.setattr("celery.canvas.Signature.delay", lambda sig, *a, **k: sent.append(sig))
    link = celery_module.celery_app.signature("cron.advance", args=["r", "done"], immutable=True)
    err = celery_module.celery_app.signature("cron.handle_failure", args=["r", "sync"], immutable=True)

    for task in (sync_tasks.run_cron_batch, cp.run_create_cron_batch):
        sent.clear()
        task.push_request(id=str(uuid.uuid4()), callbacks=[link], errbacks=[err], is_eager=False)
        try:
            with pytest.raises(Ignore):
                task.replace(task.si("r", patient_ids=["a"]))
        finally:
            task.pop_request()
        (sig,) = sent
        assert sig.kwargs == {"patient_ids": ["a"]}
        assert [s["task"] for s in sig.options["link"]] == ["cron.advance"]
        assert [s["task"] for s in sig.options["link_error"]] == ["cron.handle_failure"]


def test_create_cron_task_replaces_itself_with_the_drained_ids(monkeypatch):
    run = SimpleNamespace(id=uuid.uuid4(), puskesmas_id=uuid.uuid4(), target_date=date.today())
    fake_db = SimpleNamespace(scalar=lambda _stmt: run, close=lambda: None)
    monkeypatch.setattr(cp, "SessionLocal", lambda: fake_db)
    left = [uuid.uuid4(), uuid.uuid4()]
    calls = []

    def fake_batch(_db, _pk, **kw):
        calls.append(kw["only_ids"])
        return {"tally": {}, "drained_ids": left}

    monkeypatch.setattr(cp, "create_batch", fake_batch)
    replaced = []

    def fake_replace(sig):
        replaced.append(sig)
        raise Ignore()

    monkeypatch.setattr(cp.run_create_cron_batch, "replace", fake_replace)

    with pytest.raises(Ignore):
        cp.run_create_cron_batch(str(run.id))
    assert calls == [None]
    (sig,) = replaced
    assert sig.args == (str(run.id),)
    assert sig.kwargs == {"patient_ids": [str(p) for p in left]}

    # The resumed task passes them through as only_ids.
    replaced.clear()
    monkeypatch.setattr(cp, "create_batch",
                        lambda _db, _pk, **kw: calls.append(kw["only_ids"]) or {"tally": {}})
    cp.run_create_cron_batch(str(run.id), patient_ids=[str(p) for p in left])
    assert calls[-1] == left
    assert replaced == []


# --- the batches, against Postgres ------------------------------------------


def _db_available() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(sa.text("SELECT sync_total FROM cron_runs LIMIT 1"))
        return True
    except sa.exc.SQLAlchemyError:
        return False


@pytest.fixture
def db():
    if not _db_available():
        pytest.skip("Postgres not reachable")
    conn = engine.connect()
    trans = conn.begin()
    session = SessionLocal(bind=conn)
    session.commit = session.flush
    try:
        yield session
    finally:
        session.close()
        trans.rollback()
        conn.close()


def _puskesmas_and_run(db, sync_total=None):
    pk = Puskesmas(name=f"uji-{uuid.uuid4()}", asik_default_alamat={"provinsi": "x"},
                   asik_cred=b"x")
    db.add(pk)
    db.flush()
    run = CronRun(puskesmas_id=pk.id, target_date=date.today(), sync_total=sync_total)
    db.add(run)
    db.flush()
    return pk, run


def test_create_batch_stops_before_the_next_patient_and_resumes(db, monkeypatch):
    pk, run = _puskesmas_and_run(db, sync_total=0)
    day = date.today()
    for n in range(3):
        db.add(Patient(puskesmas_id=pk.id, nik=f"330000010180000{n}", nama="Uji",
                       filter_date=day, birth_date=date(1980, 1, 1),
                       match_status=MatchStatus.EPUS_ONLY, epus_tandai_ckg=True))
    db.flush()
    rc = FakeRedis()
    monkeypatch.setattr(cp.redis, "from_url", lambda *_a, **_k: rc)
    monkeypatch.setattr(cp.puskesmas_crud, "get_cred_decrypted", lambda _p, _k: {"u": "x"})
    monkeypatch.setattr(cp, "_build_captcha_solver", lambda _db: None)
    monkeypatch.setattr(cp.simpus_visit_crud, "blobs_for_patients",
                        lambda _db, ids: {i: encrypt_json({"pasien": {"alamat": "Jl. Uji", "status": "menikah"}}) for i in ids})
    done = []

    def one(_db, *, patient, **_k):
        done.append(patient.id)
        if len(done) == 1:
            worker_drain.start_drain(rc)  # the deploy starts while patient 1 runs
        return "created", "success"

    monkeypatch.setattr(cp, "create_one_patient", one)

    result = cp.create_batch(db, pk.id, target_date=day, limit=10, cron_run_id=run.id)
    assert len(done) == 1
    assert len(result["drained_ids"]) == 2
    assert done[0] not in result["drained_ids"]
    assert db.scalar(sa.select(CronRun.sync_total).where(CronRun.id == run.id)) == 3

    worker_drain.clear_drain(rc)  # the new worker is ready
    result = cp.create_batch(db, pk.id, target_date=day, limit=10, cron_run_id=run.id,
                             only_ids=result["drained_ids"])
    assert len(done) == 3 and len(set(done)) == 3
    assert result["drained_ids"] == []
    assert db.scalar(sa.select(CronRun.sync_total).where(CronRun.id == run.id)) == 3


def test_create_batch_outside_cron_ignores_the_flag(db, monkeypatch):
    pk, _run = _puskesmas_and_run(db)
    day = date.today()
    for n in range(2):
        db.add(Patient(puskesmas_id=pk.id, nik=f"330000020180000{n}", nama="Uji",
                       filter_date=day, birth_date=date(1980, 1, 1),
                       match_status=MatchStatus.EPUS_ONLY, epus_tandai_ckg=True))
    db.flush()
    rc = FakeRedis()
    worker_drain.start_drain(rc)
    monkeypatch.setattr(cp.redis, "from_url", lambda *_a, **_k: rc)
    monkeypatch.setattr(cp.puskesmas_crud, "get_cred_decrypted", lambda _p, _k: {"u": "x"})
    monkeypatch.setattr(cp, "_build_captcha_solver", lambda _db: None)
    monkeypatch.setattr(cp.simpus_visit_crud, "blobs_for_patients",
                        lambda _db, ids: {i: encrypt_json({"pasien": {"alamat": "Jl. Uji", "status": "menikah"}}) for i in ids})
    monkeypatch.setattr(cp, "create_one_patient", lambda *_a, **_k: ("created", "success"))

    result = cp.create_batch(db, pk.id, target_date=day, limit=10)
    assert result["tally"]["created"] == 2
    assert result["drained_ids"] == []


def _sync_fixture(db, monkeypatch, concurrency):
    pk, run = _puskesmas_and_run(db)
    blob = encrypt_json({"pasien": {"alamat": "Jl. Uji", "status": "menikah"}})
    ids = []
    for n in range(3):
        p = Patient(puskesmas_id=pk.id, nik=f"330000030180000{n}", nama="Uji",
                    filter_date=run.target_date, match_status=MatchStatus.MATCHED,
                    merged_data=blob, scraped_asik_data=blob)
        db.add(p)
        db.flush()
        ids.append(p.id)
    rc = FakeRedis()
    monkeypatch.setattr(sync_tasks.redis, "from_url", lambda *_a, **_k: rc)
    monkeypatch.setattr(sync_tasks, "SessionLocal", lambda: db)
    monkeypatch.setattr(cron_tasks, "_resolve_sync_mode", lambda _db, _run: CronSyncMode.NORMAL)
    monkeypatch.setattr(sync_tasks.puskesmas_crud, "get_cred_decrypted", lambda _p, _k: {"u": "x"})
    monkeypatch.setattr(sync_tasks, "_build_captcha_solver", lambda _db: None)
    monkeypatch.setattr(sync_tasks.patient_crud, "decrypt_merged", lambda _p: {"x": 1})
    monkeypatch.setattr(settings, "ASIK_SYNC_CONCURRENCY", concurrency)
    db.close = lambda: None  # the task closes "its" session; the fixture owns it
    replaced = []

    def fake_replace(sig):
        replaced.append(sig)
        raise Ignore()

    monkeypatch.setattr(sync_tasks.run_cron_batch, "replace", fake_replace)
    return run, ids, rc, replaced


@pytest.mark.parametrize("concurrency", [1, 2])
def test_sync_batch_hands_unreached_patients_to_the_next_worker(db, monkeypatch, concurrency):
    run, ids, rc, replaced = _sync_fixture(db, monkeypatch, concurrency)
    synced = []

    def fake_sync(*, patient, **_k):
        synced.append(patient.id)
        if len(synced) == 1:
            worker_drain.start_drain(rc)  # the deploy starts during the first patient
        return "success"

    monkeypatch.setattr(sync_tasks, "_execute_sync", fake_sync)

    with pytest.raises(Ignore):
        sync_tasks.run_cron_batch(str(run.id))
    assert len(synced) == 1
    (sig,) = replaced
    left = [uuid.UUID(p) for p in sig.kwargs["patient_ids"]]
    assert sorted(left + synced) == sorted(ids) and synced[0] not in left
    assert db.scalar(sa.select(CronRun.sync_total).where(CronRun.id == run.id)) == 3

    # The next worker: flag cleared, the replacement syncs only the rest and
    # leaves the run's total alone.
    worker_drain.clear_drain(rc)
    replaced.clear()
    sync_tasks.run_cron_batch(str(run.id), patient_ids=sig.kwargs["patient_ids"])
    assert sorted(synced) == sorted(ids)
    assert replaced == []
    assert db.scalar(sa.select(CronRun.sync_total).where(CronRun.id == run.id)) == 3
