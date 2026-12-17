"""The CREATE step adds its patients to CronRun.sync_total.

The run page's "Isi dan daftarkan ke ASIK" row counts every SyncJob of the run
(sync and create share cron_run_id) against sync_total, which the sync step
stamps with its own count only. Without the create step's share the row read
e.g. "4/1 pasien". No browser and no ASIK: create_one_patient and the captcha
solver are stubbed. Self-skips without a migrated Postgres.
"""

from __future__ import annotations

import uuid
from datetime import date

import pytest
import sqlalchemy as sa

from app.core.security import encrypt_json
from app.database import SessionLocal, engine
from app.models.cron_run import CronRun
from app.models.patient import MatchStatus, Patient
from app.models.puskesmas import Puskesmas
from app.tasks import create_patient as cp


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


def test_create_step_adds_its_patients_to_sync_total(db, monkeypatch):
    day = date.today()
    pk = Puskesmas(name=f"uji-{uuid.uuid4()}", asik_default_alamat={"provinsi": "x"},
                   asik_cred=b"x")
    db.add(pk)
    db.flush()
    run = CronRun(puskesmas_id=pk.id, target_date=day, sync_total=1)
    db.add(run)
    rows = [
        # creatable (adult, own NIK)
        ("3300000101800001", date(1980, 1, 1)),
        ("3300000202800002", date(1980, 2, 2)),
        # under 6 → needs the wali flow, no job is opened for them
        ("3300000303230003", date(day.year - 3, 3, 3)),
    ]
    for nik, born in rows:
        db.add(Patient(puskesmas_id=pk.id, nik=nik, nama="Uji", filter_date=day,
                       birth_date=born, match_status=MatchStatus.EPUS_ONLY,
                       epus_tandai_ckg=True))
    db.flush()
    monkeypatch.setattr(cp.puskesmas_crud, "get_cred_decrypted", lambda _p, _k: {"u": "x"})
    monkeypatch.setattr(cp, "_build_captcha_solver", lambda _db: None)
    monkeypatch.setattr(cp.simpus_visit_crud, "blobs_for_patients",
                        lambda _db, ids: {i: encrypt_json({"x": 1}) for i in ids})
    monkeypatch.setattr(cp, "create_one_patient", lambda *_a, **_k: ("created", "success"))

    cp.create_batch(db, pk.id, target_date=day, limit=10, cron_run_id=run.id)

    total = db.scalar(sa.select(CronRun.sync_total).where(CronRun.id == run.id))
    assert total == 1 + 2  # sync's 1 + two creatable; the under-6 patient adds none
