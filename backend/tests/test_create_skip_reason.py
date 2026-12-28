"""Why a "Hanya SIMPUS" patient is not (yet) registered in ASIK — computed on read.

Pure tests pin each code, the first-match order and the wording shared with the
sync list. The ``*_db`` tests (self-skip without a migrated Postgres) pin the
contract that matters: the patients the CREATE step actually attempts are
exactly the rows the patient list labels ``menunggu_jadwal`` — and the list
stays one query (+ count) however many rows it returns. No browser, no ASIK:
create_one_patient and the captcha solver are stubbed.
"""

from __future__ import annotations

import uuid
from datetime import UTC, date, datetime, timedelta
from types import SimpleNamespace

import pytest
import sqlalchemy as sa
from fastapi.testclient import TestClient

from app.api import deps
from app.api.deps import get_db
from app.core.security import create_access_token, encrypt_json
from app.main import app
from app.models.cron_config import CronConfig, CronMergeMode, CronSyncMode
from app.models.patient import MatchStatus, Patient
from app.models.puskesmas import Puskesmas
from app.models.scrape_job import TriggererType
from app.models.simpus_visit import SimpusVisit
from app.models.sync_job import SyncJob, SyncStatus
from app.models.user import User
from app.services import create_skip_reason as skip
from app.services import sync_failure_reason as sfr
from app.services.sync_failure_reason import failure_reason
from app.tasks import create_patient as cp

TODAY = date(2026, 12, 17)
ADULT_NIK, ADULT_BORN = "3300000101800001", date(1980, 1, 1)  # NIK DDMMYY = 010180
OPEN = skip.Schedule(
    ada=True, enabled=True, sync_mode=CronSyncMode.NORMAL, create_new=True,
    lookback_days=3, has_cred=True, paused=False, has_alamat=True,
)


def _row(**over):
    vals = {
        "match_status": MatchStatus.EPUS_ONLY, "asik_synced_at": None,
        "has_simpus_data": True, "epus_tandai_ckg": True, "filter_date": TODAY,
        "nik": ADULT_NIK, "birth_date": ADULT_BORN, "same_year_asik_date": None,
        "asik_create_block": None, "asik_create_block_detail": None, "has_sync_job": False,
    }
    vals.update(over)
    return SimpleNamespace(**vals)


def _code(row=None, sched=OPEN, today=TODAY):
    block = skip.create_block(row or _row(), today, sched)
    return block[0] if block else None


# ───────────────────────────── per code ──────────────────────────────────────


@pytest.mark.parametrize("over,code", [
    ({"asik_synced_at": datetime(2026, 12, 16, 14, 0, tzinfo=UTC)},
     skip.TERDAFTAR_MENUNGGU_BACA),
    ({"epus_tandai_ckg": False}, skip.BELUM_TANDAI_CKG),
    ({"epus_tandai_ckg": None}, skip.BELUM_TANDAI_CKG),
    ({"filter_date": date(2025, 12, 31)}, skip.TAHUN_LALU),
    ({"birth_date": None}, skip.TANGGAL_LAHIR_KOSONG),
    ({"nik": "3300000303230003", "birth_date": date(2023, 3, 3)}, skip.PERLU_WALI_BALITA),
    ({"birth_date": date(2016, 5, 5)}, skip.PERLU_WALI_NIK),  # adult's NIK on a child
    ({"same_year_asik_date": date(2026, 3, 1)}, skip.ADA_DI_ASIK_TANGGAL_LAIN),
    ({"asik_create_block": "already_served"}, skip.SUDAH_MENERIMA_LAYANAN),
    ({"asik_create_block": "dukcapil_invalid"}, skip.DITOLAK_DUKCAPIL),
    ({"asik_create_block": "simpus_data_kurang"}, skip.DATA_SIMPUS_KURANG),
    ({"filter_date": TODAY - timedelta(days=3)}, skip.DI_LUAR_JANGKAUAN),
    # Out of the window after a failed attempt: the failure, not a backfill.
    ({"filter_date": TODAY - timedelta(days=3), "has_sync_job": True}, skip.GAGAL_DAFTAR),
    ({"has_sync_job": True}, skip.MENUNGGU_JADWAL),  # in the window: retried
    ({}, skip.MENUNGGU_JADWAL),
])
def test_patient_level_codes(over, code):
    assert _code(_row(**over)) == code


@pytest.mark.parametrize("sched,code", [
    (skip.Schedule(), skip.JADWAL_MATI),  # no cron config at all
    (skip.Schedule(**{**OPEN.__dict__, "enabled": False}), skip.JADWAL_MATI),
    (skip.Schedule(**{**OPEN.__dict__, "sync_mode": CronSyncMode.OFF}), skip.ISI_ASIK_MATI),
    (skip.Schedule(**{**OPEN.__dict__, "create_new": False}), skip.DAFTAR_BARU_MATI),
    (skip.Schedule(**{**OPEN.__dict__, "has_cred": False}), skip.KREDENSIAL_KOSONG),
    (skip.Schedule(**{**OPEN.__dict__, "paused": True}), skip.LOGIN_DIJEDA),
    (skip.Schedule(**{**OPEN.__dict__, "has_alamat": False}), skip.ALAMAT_KOSONG),
    (skip.Schedule(**{**OPEN.__dict__, "sync_mode": CronSyncMode.FORCE_RESYNC}),
     skip.MENUNGGU_JADWAL),
])
def test_schedule_codes(sched, code):
    assert _code(sched=sched) == code


def test_not_epus_only_or_no_simpus_visit_has_no_status():
    assert skip.create_block(_row(match_status=MatchStatus.MATCHED), TODAY, OPEN) is None
    assert skip.create_block(_row(match_status=MatchStatus.ASIK_ONLY), TODAY, OPEN) is None
    # Legacy ePuskesmas-only row: the CREATE step skips it (no SIMPUS visit).
    assert skip.create_block(_row(has_simpus_data=False), TODAY, OPEN) is None


def test_window_mirrors_dispatch_due():
    # lookback 3, offset 0 → [today-2 .. today]; offset -1 → [today-3 .. today-1].
    assert _code(_row(filter_date=TODAY - timedelta(days=2))) == skip.MENUNGGU_JADWAL
    assert _code(_row(filter_date=TODAY - timedelta(days=3))) == skip.DI_LUAR_JANGKAUAN
    yesterday = skip.Schedule(**{**OPEN.__dict__, "target_offset_days": -1})
    assert _code(_row(filter_date=TODAY - timedelta(days=3)), yesterday) == skip.MENUNGGU_JADWAL
    one = skip.Schedule(**{**OPEN.__dict__, "lookback_days": 0})  # max(1, …) like the cron
    assert _code(_row(filter_date=TODAY - timedelta(days=1)), one) == skip.DI_LUAR_JANGKAUAN
    reason = skip.create_block(_row(filter_date=TODAY - timedelta(days=9)), TODAY, OPEN)[1]
    assert "3 hari terakhir" in reason


def test_order_first_match_wins():
    # Every patient-level problem at once → the earliest in the documented order.
    worst = _row(
        epus_tandai_ckg=False, filter_date=date(2025, 6, 1), birth_date=None,
        same_year_asik_date=date(2025, 1, 1), asik_create_block="already_served",
    )
    order = [
        ({}, skip.BELUM_TANDAI_CKG),
        ({"epus_tandai_ckg": True}, skip.TAHUN_LALU),
        ({"filter_date": TODAY}, skip.TANGGAL_LAHIR_KOSONG),
        ({"birth_date": ADULT_BORN}, skip.ADA_DI_ASIK_TANGGAL_LAIN),
        ({"same_year_asik_date": None}, skip.SUDAH_MENERIMA_LAYANAN),
        ({"asik_create_block": None}, skip.JADWAL_MATI),
    ]
    vals = dict(worst.__dict__)
    for over, code in order:
        vals.update(over)
        assert _code(SimpleNamespace(**vals), skip.Schedule()) == code
    # Patient-level gates come before the schedule; the schedule before the window.
    old = _row(filter_date=TODAY - timedelta(days=30))
    assert _code(old, skip.Schedule()) == skip.JADWAL_MATI
    assert _code(old) == skip.DI_LUAR_JANGKAUAN
    synced = _row(asik_synced_at=datetime(2026, 12, 1, tzinfo=UTC), epus_tandai_ckg=False)
    assert _code(synced, skip.Schedule()) == skip.TERDAFTAR_MENUNGGU_BACA


def test_reason_texts_carry_dates():
    r = skip.create_block(_row(asik_synced_at=datetime(2026, 12, 16, 20, 0, tzinfo=UTC)),
                          TODAY, OPEN)[1]
    assert "17/12/2026" in r  # 20:00 UTC = 03:00 WIB next day
    r = skip.create_block(_row(same_year_asik_date=date(2026, 3, 1)), TODAY, OPEN)[1]
    assert "01/03/2026" in r


# ───────────────────────────── wording guard ─────────────────────────────────


@pytest.mark.parametrize("code,error_message,shared", [
    (skip.SUDAH_MENERIMA_LAYANAN, "already_served: x", sfr.ALREADY_SERVED_REASON),
    (skip.DITOLAK_DUKCAPIL, "dukcapil_invalid: x", sfr.DUKCAPIL_REASON),
    (skip.KREDENSIAL_KOSONG, sfr.CRED_NOT_SET_MARKER, sfr.CRED_NOT_SET_REASON),
    (skip.LOGIN_DIJEDA, "Login ASIK dijeda: x", sfr.LOGIN_PAUSED_REASON),
    (skip.ALAMAT_KOSONG, "puskesmas has no ASIK default alamat configured", sfr.NO_ALAMAT_REASON),
])
def test_shared_sentences_are_the_sync_list_ones(code, error_message, shared):
    # Same object the sync list's failure_reason returns — not a copy that can drift.
    assert skip._ALASAN[code] is shared
    assert failure_reason(SyncStatus.FAILED, error_message, None) is shared


def test_every_code_has_a_sentence():
    computed = {skip.TERDAFTAR_MENUNGGU_BACA, skip.ADA_DI_ASIK_TANGGAL_LAIN,
                skip.DI_LUAR_JANGKAUAN, skip.GAGAL_DAFTAR, skip.DATA_SIMPUS_KURANG,
                skip.SIMPUS_DATA_KURANG_BLOCK}
    assert set(skip.WALI_CODES) <= set(skip._ALASAN)
    codes = {v for k, v in vars(skip).items() if k.isupper() and isinstance(v, str)
             and k not in ("_NYALAKAN",)}
    assert codes - computed <= set(skip._ALASAN)


# ───────────────────────────── SIMPUS data gate ──────────────────────────────


@pytest.mark.parametrize("pasien,kurang", [
    ({"alamat": "Jl. A", "status": "menikah"}, []),
    ({"alamat": "", "rt": "003", "status": "belum_menikah"}, []),  # RT/RW alone is an address
    ({"dusun": "Krajan", "status": "janda"}, []),
    ({"alamat": " ", "status": "menikah"}, ["alamat"]),
    ({"alamat": "Jl. A", "status": None}, ["status perkawinan"]),
    ({"alamat": "Jl. A", "status": "cerai"}, ["status perkawinan"]),  # not an ASIK value
    ({}, ["alamat", "status perkawinan"]),
])
def test_simpus_data_kurang(pasien, kurang):
    assert skip.simpus_data_kurang({"pasien": pasien}) == kurang
    assert skip.simpus_data_kurang(None) == ["alamat", "status perkawinan"]


def test_data_kurang_reason_names_the_fields():
    r = skip.create_block(_row(asik_create_block="simpus_data_kurang",
                               asik_create_block_detail={"kurang": ["alamat", "status perkawinan"]}),
                          TODAY, OPEN)
    assert r == (skip.DATA_SIMPUS_KURANG, (
        "Alamat, status perkawinan pasien di SIMPUS kosong, padahal wajib saat"
        " pendaftaran ASIK. Lengkapi di SIMPUS; pasien didaftarkan pada jadwal berikutnya."))
    assert skip.alasan_data_kurang(None).startswith("Data pasien di SIMPUS kosong")
    assert failure_reason(SyncStatus.FAILED, "simpus_data_kurang: alamat kosong di SIMPUS", None) \
        is sfr.SIMPUS_DATA_KURANG_REASON


def test_wali_gate_is_shared_with_create_patient():
    exam = date(2026, 8, 31)
    assert cp._wali_block_reason(ADULT_NIK, ADULT_BORN, exam) is None
    for nik, born, code in [
        (ADULT_NIK, None, skip.TANGGAL_LAHIR_KOSONG),
        ("3300000303230003", date(2023, 3, 3), skip.PERLU_WALI_BALITA),
        (ADULT_NIK, date(2016, 5, 5), skip.PERLU_WALI_NIK),
    ]:
        assert skip.wali_block(nik, born, exam) == code
        assert cp._wali_block_reason(nik, born, exam) == cp._WALI_BLOCK_TEXT[code]


# ───────────────────────────── real Postgres ─────────────────────────────────


def _db_available() -> bool:
    try:
        from app.database import engine

        with engine.connect() as conn:
            conn.execute(sa.text("SELECT content_hash FROM simpus_visits LIMIT 1"))
        return True
    except sa.exc.SQLAlchemyError:
        return False


@pytest.fixture
def real_db(monkeypatch):
    if not _db_available():
        pytest.skip("Postgres (migrated) not reachable")
    from app.database import SessionLocal, engine

    monkeypatch.setattr(deps, "is_revoked", lambda payload: False)
    conn = engine.connect()
    trans = conn.begin()
    session = SessionLocal(bind=conn, join_transaction_mode="create_savepoint")
    app.dependency_overrides[get_db] = lambda: session
    try:
        yield session
    finally:
        app.dependency_overrides.pop(get_db, None)
        session.close()
        trans.rollback()
        conn.close()


def _seed_puskesmas(db, **cfg_over):
    pk = Puskesmas(name=f"uji-alasan-{uuid.uuid4()}", asik_cred=b"x",
                   asik_default_alamat={"provinsi": {"name": "P", "code": "1"}})
    db.add(pk)
    db.flush()
    user = User(full_name="Petugas Uji", username=f"p-{uuid.uuid4()}", puskesmas_id=pk.id)
    cfg_vals = {
        "puskesmas_id": pk.id, "hour": 20, "minute": 0, "target_offset_days": 0,
        "lookback_days": 3, "enabled": True, "merge_mode": CronMergeMode.NORMAL,
        "sync_mode": CronSyncMode.NORMAL, "create_new": True,
        "next_run_at": datetime(2027, 1, 1, tzinfo=UTC),
    }
    cfg_vals.update(cfg_over)
    db.add_all([user, CronConfig(**cfg_vals)])
    db.flush()
    return pk, user


def _patient(db, pk, nik, *, day, born=ADULT_BORN, visit=True, **over):
    vals = {"puskesmas_id": pk.id, "nik": nik, "nama": "Uji", "filter_date": day,
            "birth_date": born, "match_status": MatchStatus.EPUS_ONLY, "epus_tandai_ckg": True}
    vals.update(over)
    p = Patient(**vals)
    db.add(p)
    if visit:
        db.add(SimpusVisit(puskesmas_id=pk.id, id_kunjungan=abs(hash(nik)) % 10**8, nik=nik,
                           nama="Uji", tanggal=day, data=encrypt_json({"x": 1})))
    db.flush()
    return p


def _list(user):
    h = {"Authorization": f"Bearer {create_access_token(user.id, 'user')}"}
    r = TestClient(app).get("/patients", params={"size": 100}, headers=h)
    assert r.status_code == 200, r.text
    return r.json()


def test_create_batch_attempts_exactly_the_menunggu_jadwal_rows_db(real_db, monkeypatch):
    db = real_db
    today = skip.today_wib()
    pk, user = _seed_puskesmas(db)
    kid_born = date(today.year - 3, 3, 3)
    kid_nik = f"3300000303{kid_born.year % 100:02d}0003"  # own NIK (DDMMYY = birth)
    rows = {
        skip.TERDAFTAR_MENUNGGU_BACA: _patient(
            db, pk, "3300000101800011", day=today, asik_synced_at=datetime.now(UTC)),
        skip.BELUM_TANDAI_CKG: _patient(db, pk, "3300000101800012", day=today,
                                        epus_tandai_ckg=False),
        skip.TAHUN_LALU: _patient(db, pk, "3300000101800013",
                                  day=date(today.year - 1, 12, 31)),
        skip.TANGGAL_LAHIR_KOSONG: _patient(db, pk, "3300000101800014", day=today, born=None),
        skip.PERLU_WALI_BALITA: _patient(db, pk, kid_nik, day=today, born=kid_born),
        skip.PERLU_WALI_NIK: _patient(db, pk, "3300000101800015", day=today,
                                      born=date(today.year - 10, 5, 5)),
        skip.ADA_DI_ASIK_TANGGAL_LAIN: _patient(db, pk, "3300000101800016", day=today),
        skip.SUDAH_MENERIMA_LAYANAN: _patient(db, pk, "3300000101800017", day=today,
                                              asik_create_block="already_served"),
        skip.DITOLAK_DUKCAPIL: _patient(db, pk, "3300000101800020", day=today,
                                        asik_create_block="dukcapil_invalid"),
        skip.MENUNGGU_JADWAL: _patient(db, pk, "3300000101800018", day=today),
        None: _patient(db, pk, "3300000101800019", day=today, visit=False),  # ePus-only
    }
    # The same person already screened in ASIK this year, on another row.
    asik_twin = _patient(db, pk, "3300000101800016", day=today, visit=False,
                         ruangan="asik", match_status=MatchStatus.ASIK_ONLY,
                         scraped_asik_data=b"asik")

    got = {i["id"]: i["asik_status"] for i in _list(user)["items"]}
    expected = {str(p.id): code for code, p in rows.items()}
    expected[str(asik_twin.id)] = None
    assert got == expected

    attempted: list[uuid.UUID] = []

    def fake_create(_db, *, patient, **_k):
        attempted.append(patient.id)
        return "created", "success"

    monkeypatch.setattr(cp.puskesmas_crud, "get_cred_decrypted", lambda _p, _k: {"u": "x"})
    monkeypatch.setattr(cp, "_build_captcha_solver", lambda _db: None)
    monkeypatch.setattr(cp, "create_one_patient", fake_create)
    cp.create_batch(db, pk.id, target_date=None, limit=100)

    menunggu = {pid for pid, code in got.items() if code == skip.MENUNGGU_JADWAL}
    assert {str(i) for i in attempted} == menunggu == {str(rows[skip.MENUNGGU_JADWAL].id)}


def test_detail_reports_schedule_reason_and_last_failed_attempt_db(real_db):
    db = real_db
    today = skip.today_wib()
    pk, user = _seed_puskesmas(db, create_new=False)
    p = _patient(db, pk, ADULT_NIK, day=today)
    h = {"Authorization": f"Bearer {create_access_token(user.id, 'user')}"}
    client = TestClient(app)
    body = client.get(f"/patients/{p.id}", headers=h).json()
    assert (body["asik_status"], body["asik_perlu_wali"]) == (skip.DAFTAR_BARU_MATI, False)

    db.execute(sa.update(CronConfig).where(CronConfig.puskesmas_id == pk.id)
               .values(create_new=True))
    db.add(SyncJob(puskesmas_id=pk.id, patient_id=p.id, triggered_by_id=pk.id,
                   triggered_by_type=TriggererType.CRON, status=SyncStatus.FAILED,
                   error_message="dukcapil_invalid: Traceback secret"))
    db.flush()
    r = client.get(f"/patients/{p.id}", headers=h)
    body = r.json()
    assert body["asik_status"] == skip.GAGAL_DAFTAR
    assert body["asik_status_alasan"].startswith("NIK, nama, atau tanggal lahir")
    assert "Traceback" not in r.text

    # Out of the lookback window: the list says "failed, not retried" (no
    # backfill advice); the detail still names the failure.
    old = _patient(db, pk, "3300000101800031", day=today - timedelta(days=10))
    db.add(SyncJob(puskesmas_id=pk.id, patient_id=old.id, triggered_by_id=pk.id,
                   triggered_by_type=TriggererType.CRON, status=SyncStatus.FAILED,
                   error_message="dukcapil_invalid: x"))
    fresh_old = _patient(db, pk, "3300000101800032", day=today - timedelta(days=10))
    db.flush()
    items = {i["id"]: i for i in _list(user)["items"]}
    assert items[str(old.id)]["asik_status"] == skip.GAGAL_DAFTAR
    assert "backfill" not in items[str(old.id)]["asik_status_alasan"]
    assert items[str(fresh_old.id)]["asik_status"] == skip.DI_LUAR_JANGKAUAN
    body = client.get(f"/patients/{old.id}", headers=h).json()
    assert body["asik_status_alasan"].startswith("NIK, nama, atau tanggal lahir")

    # A missing birth date is its own reason, not "Perlu data wali".
    nobirth = _patient(db, pk, "3300000101800033", day=today, born=None)
    body = client.get(f"/patients/{nobirth.id}", headers=h).json()
    assert (body["asik_status"], body["asik_perlu_wali"]) == (
        skip.TANGGAL_LAHIR_KOSONG, False,
    )


def test_soft_deleted_config_never_matches_and_rows_are_not_duplicated_db(real_db):
    db = real_db
    today = skip.today_wib()
    pk, user = _seed_puskesmas(db)
    _patient(db, pk, ADULT_NIK, day=today)
    # A soft-deleted older config next to the live one.
    db.add(CronConfig(puskesmas_id=pk.id, hour=1, minute=0, target_offset_days=0,
                      lookback_days=3, enabled=False, merge_mode=CronMergeMode.NORMAL,
                      sync_mode=CronSyncMode.OFF, create_new=False,
                      next_run_at=datetime(2027, 1, 1, tzinfo=UTC),
                      deleted_at=datetime.now(UTC)))
    db.flush()
    body = _list(user)
    assert body["total"] == 1 and len(body["items"]) == 1
    assert body["items"][0]["asik_status"] == skip.MENUNGGU_JADWAL
    # Only the deleted one left → no schedule, still one row.
    db.execute(sa.update(CronConfig).where(CronConfig.puskesmas_id == pk.id,
                                           CronConfig.deleted_at.is_(None))
               .values(deleted_at=datetime.now(UTC)))
    db.flush()
    body = _list(user)
    assert body["total"] == 1 and len(body["items"]) == 1
    assert body["items"][0]["asik_status"] == skip.JADWAL_MATI


def test_list_query_count_does_not_grow_with_rows_db(real_db):
    from app.database import engine

    db = real_db
    today = skip.today_wib()
    pk, user = _seed_puskesmas(db)
    statements: list[str] = []

    def count(_conn, _cursor, statement, *_a):
        statements.append(statement)

    def run() -> int:
        statements.clear()
        sa.event.listen(engine, "before_cursor_execute", count)
        try:
            _list(user)
        finally:
            sa.event.remove(engine, "before_cursor_execute", count)
        return len(statements)

    _patient(db, pk, "3300000101800021", day=today)
    one = run()
    for i in range(2, 8):
        _patient(db, pk, f"33000001018000{20 + i}", day=today,
                 epus_tandai_ckg=bool(i % 2), born=None if i == 3 else ADULT_BORN)
    assert run() == one
    # The page itself is one SELECT + one COUNT, both against patients.
    assert sum("FROM patients" in s for s in statements) == 2


@pytest.mark.parametrize("outcome,stored", [
    ("already_served", "already_served"),
    ("dukcapil_invalid", "dukcapil_invalid"),
    ("error", None),  # a transient failure is retried at the next run
])
def test_register_answer_that_cannot_change_blocks_the_retry_db(
    real_db, monkeypatch, outcome, stored,
):
    db = real_db
    today = skip.today_wib()
    pk, _user = _seed_puskesmas(db)
    p = _patient(db, pk, ADULT_NIK, day=today)
    job = SyncJob(puskesmas_id=pk.id, patient_id=p.id, triggered_by_id=pk.id,
                  triggered_by_type=TriggererType.CRON)
    db.add(job)
    db.flush()
    monkeypatch.setattr(cp, "_build_step2", lambda *_a: {"alamat": "x"})
    monkeypatch.setattr(cp, "_build_register_config", lambda **_k: {})
    monkeypatch.setattr(cp, "_run_register", lambda **_k: {"outcome": outcome})

    got, status = cp.create_one_patient(
        db, job=job, patient=p, simpus={"pasien": {"alamat": "Jl. Uji", "status": "menikah"}}, puskesmas=pk,
            base_url="http://asik",
        creds={}, captcha_solver={}, headless=True, redis_client=object(),
        cancel_key_str="k",
    )

    assert (got, status) == (outcome, "failed")
    assert db.scalar(sa.select(Patient.asik_create_block).where(Patient.id == p.id)) == stored
    # The CREATE step skips a blocked row (and only that).
    attempted: list[uuid.UUID] = []
    monkeypatch.setattr(cp.puskesmas_crud, "get_cred_decrypted", lambda _p, _k: {"u": "x"})
    monkeypatch.setattr(cp, "_build_captcha_solver", lambda _db: None)
    monkeypatch.setattr(cp, "create_one_patient",
                        lambda _db, *, patient, **_k: attempted.append(patient.id) or ("x", "x"))
    cp.create_batch(db, pk.id, target_date=None, limit=10)
    assert attempted == ([] if stored else [p.id])


def test_probe_skips_the_patients_create_never_sends_db(real_db, monkeypatch):
    # The dry-run probe used to send under-6s to ASIK and count the wali
    # dead-end as an error (3 of 9 "errors" on BONANG I, 2026-12-22).
    db = real_db
    today = skip.today_wib()
    pk, _user = _seed_puskesmas(db)
    kid_born = date(today.year - 3, 3, 3)
    kid = _patient(db, pk, f"3300000303{kid_born.year % 100:02d}0003", day=today, born=kid_born)
    adult = _patient(db, pk, ADULT_NIK, day=today)
    sent: list[str] = []
    monkeypatch.setattr(cp.puskesmas_crud, "get_cred_decrypted", lambda _p, _k: {"u": "x"})
    monkeypatch.setattr(cp, "_build_captcha_solver", lambda _db: None)
    monkeypatch.setattr(cp, "_decrypt_visit", lambda _blob: {"x": 1})
    monkeypatch.setattr(cp, "_build_register_config", lambda **k: {"nik": k["patient"].nik})
    monkeypatch.setattr(cp, "_run_register",
                        lambda *, cfg, **_k: sent.append(cfg["nik"]) or {"outcome": "would_create"})

    res = cp.probe_batch(db, pk.id, limit=10)

    assert sent == [adult.nik]
    assert kid.nik not in sent
    assert res["tally"]["needs_wali"] == 1
    assert res["tally"]["would_create"] == 1
    assert res["tally"]["error"] == 0
