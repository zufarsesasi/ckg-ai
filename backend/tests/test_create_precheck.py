"""The CREATE step asks ASIK's register-pre before opening the registration
form (decided 2026-12-23). ALREADY_SCREENED / INVALID_DATA settle the patient
without the ~84 s form; VALID, an unknown code or no answer still go through
the normal register flow, so a failed precheck never skips anyone. The
"where/when" of ALREADY_SCREENED reaches the petugas' reason. No browser, no
ASIK: the runner is stubbed. DB tests self-skip without Postgres.
"""

from __future__ import annotations

import uuid
from datetime import date

import pytest
import sqlalchemy as sa

from app.core.security import encrypt_json
from app.database import SessionLocal, engine
from app.models.patient import MatchStatus, Patient
from app.models.puskesmas import Puskesmas
from app.models.sync_job import SyncJob, SyncStatus
from app.services import create_skip_reason as skip
from app.services import sync_failure_reason as sfr
from app.tasks import create_patient as cp

FULL = {"pasien": {"nama_lengkap": "Uji", "alamat": "Jl. Uji", "status": "menikah"}}
SERVED = {"tempat": "BONANG I", "tanggal": "2026-08-10", "layanan": "CKG Umum"}


# --- the petugas' sentence ---------------------------------------------------


def test_reason_names_where_and_when():
    assert skip.alasan_sudah_dilayani(SERVED) == (
        "Pasien sudah tercatat menerima layanan di ASIK: CKG Umum di BONANG I pada"
        " 10/08/2026. CKG hanya sekali setahun, jadi tidak didaftarkan lagi."
    )


def test_reason_without_detail_is_the_shared_sentence():
    assert skip.alasan_sudah_dilayani(None) is sfr.ALREADY_SERVED_REASON
    assert skip.alasan_sudah_dilayani({}) is sfr.ALREADY_SERVED_REASON
    assert skip.alasan_sudah_dilayani({"tanggal": "bukan tanggal"}) is sfr.ALREADY_SERVED_REASON
    assert "pada" not in skip.alasan_sudah_dilayani({"tempat": "X", "tanggal": "?"})


# --- create_batch, against Postgres -----------------------------------------


def _db_available() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(sa.text("SELECT asik_create_block_detail FROM patients LIMIT 1"))
        return True
    except sa.exc.SQLAlchemyError:
        return False


@pytest.fixture
def db():
    if not _db_available():
        pytest.skip("Postgres not reachable (or migration 0050 not applied)")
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


class FakeRedis:
    def __getattr__(self, _name):
        return lambda *_a, **_k: None


@pytest.fixture
def batch(db, monkeypatch, tmp_path):
    day = date.today()
    pk = Puskesmas(name=f"uji-{uuid.uuid4()}", asik_default_alamat={"provinsi": "x"},
                   asik_cred=b"x")
    db.add(pk)
    db.flush()
    ids = {}
    for label, nik in (("served", "3300000101800001"), ("invalid", "3300000202800002"),
                       ("valid", "3300000303800003"), ("unanswered", "3300000404800004")):
        p = Patient(puskesmas_id=pk.id, nik=nik, nama="Uji", filter_date=day,
                    birth_date=date(1980, 1, 1), match_status=MatchStatus.EPUS_ONLY,
                    epus_tandai_ckg=True)
        db.add(p)
        db.flush()
        ids[label] = p.id
    visits: dict = {}
    monkeypatch.setattr(cp.redis, "from_url", lambda *_a, **_k: FakeRedis())
    monkeypatch.setattr(cp.puskesmas_crud, "get_cred_decrypted", lambda _p, _k: {"email": "x"})
    monkeypatch.setattr(cp, "_build_captcha_solver", lambda _db: None)
    monkeypatch.setattr(cp, "_asik_session_dir", lambda _pk: tmp_path)
    monkeypatch.setattr(cp, "_build_step2", lambda *_a: {})
    monkeypatch.setattr(cp.simpus_visit_crud, "blobs_for_patients",
                        lambda _db, pids: {i: encrypt_json(visits.get(i, FULL)) for i in pids})
    registered = []

    def fake_register(*, cfg, **_k):
        registered.append(cfg["register"]["nik"])
        return {"outcome": "error", "error": "stub"}

    monkeypatch.setattr(cp, "_run_register", fake_register)
    return pk, ids, registered, day, visits


def _state(db, pid):
    return db.execute(sa.select(Patient.asik_create_block, Patient.asik_create_block_detail)
                      .where(Patient.id == pid)).one()


def _job_error(db, pid):
    return db.scalar(sa.select(SyncJob.error_message).where(SyncJob.patient_id == pid))


def test_precheck_settles_served_and_invalid_without_the_form(db, monkeypatch, batch):
    pk, ids, registered, day, _visits = batch
    asked = []

    def fake_precheck(*, items, **_k):
        asked.extend(i["key"] for i in items)
        return {"outcome": "precheck", "precheck": {
            str(ids["served"]): {"code": "ALREADY_SCREENED", "is_valid": False, "served": SERVED},
            str(ids["invalid"]): {"code": "INVALID_DATA", "is_valid": False, "served": None},
            str(ids["valid"]): {"code": "VALID", "is_valid": True, "served": None},
            # "unanswered": its register-pre call failed → not in the map
        }}

    monkeypatch.setattr(cp, "_precheck_batch", fake_precheck)
    result = cp.create_batch(db, pk.id, target_date=day, limit=10)

    assert sorted(asked) == sorted(str(i) for i in ids.values())  # one runner, everyone asked
    # Only VALID and the unanswered one open the form.
    assert sorted(registered) == ["3300000303800003", "3300000404800004"]
    assert result["tally"]["already_served"] == 1
    assert result["tally"]["dukcapil_invalid"] == 1

    assert _state(db, ids["served"]) == ("already_served", SERVED)
    assert _state(db, ids["invalid"]) == ("dukcapil_invalid", None)
    assert _state(db, ids["valid"]) == (None, None)
    # Same job messages as the form path, so the sync list's reasons still map.
    assert sfr.failure_reason(SyncStatus.FAILED, _job_error(db, ids["served"]), 0, None) \
        == sfr.ALREADY_SERVED_REASON
    assert sfr.failure_reason(SyncStatus.FAILED, _job_error(db, ids["invalid"]), 0, None) \
        == sfr.DUKCAPIL_REASON


def test_no_precheck_answer_means_the_normal_flow_for_everyone(db, monkeypatch, batch):
    pk, _ids, registered, day, _visits = batch
    monkeypatch.setattr(cp, "_precheck_batch",
                        lambda **_k: {"outcome": "error", "error": "runner crashed"})
    cp.create_batch(db, pk.id, target_date=day, limit=10)
    assert len(registered) == 4


def test_exhausted_login_in_the_precheck_stops_the_batch(db, monkeypatch, batch):
    pk, _ids, registered, day, _visits = batch
    monkeypatch.setattr(cp, "_precheck_batch",
                        lambda **_k: {"outcome": "error", "login_exhausted": True})
    counted = []
    monkeypatch.setattr(cp.breaker, "record_login_exhausted", lambda _db, pid: counted.append(pid))
    cp.create_batch(db, pk.id, target_date=day, limit=10)
    assert registered == []  # no second login with the same credential
    assert counted == [pk.id]


def test_a_visit_missing_required_identity_is_never_registered(db, monkeypatch, batch):
    # Defense in depth: the SIMPUS pull normally holds these rows; one that
    # slipped through (or the manual route) fails without opening ASIK's form,
    # and nothing is defaulted ("Belum Menikah" was, until 2026-12-28).
    pk, ids, registered, day, visits = batch
    visits[ids["valid"]] = {"pasien": {"nama_lengkap": "Uji", "alamat": "", "status": None}}
    monkeypatch.setattr(cp, "_precheck_batch", lambda **_k: {"outcome": "precheck", "precheck": {
        str(i): {"code": "VALID", "is_valid": True, "served": None} for i in ids.values()}})
    cp.create_batch(db, pk.id, target_date=day, limit=10)
    assert "3300000303800003" not in registered
    assert len(registered) == 3
    assert sfr.failure_reason(SyncStatus.FAILED, _job_error(db, ids["valid"]), 0, None) \
        is sfr.SIMPUS_DATA_KURANG_REASON
