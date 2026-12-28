"""A corrected SIMPUS visit is re-merged and re-synced (decided 2026-12-17).

store_visits compares each visit's content_hash (HMAC of its simpus_to_asik
conversion) with the stored one; a change resets merged_at + asik_synced_at on
the paired MATCHED row (and merged_at on its cross-date twin). DB tests run in
a rolled-back transaction and self-skip without a migrated Postgres.
"""

from __future__ import annotations

import inspect
import uuid
from datetime import UTC, date, datetime

import pytest
import sqlalchemy as sa
from sqlalchemy import select

from app.core.security import encrypt_json
from app.database import SessionLocal, engine
from app.models.patient import MatchStatus, Patient
from app.models.puskesmas import Puskesmas
from app.tasks import simpus as simpus_mod

DAY = date(2026, 12, 14)
NOW = datetime(2026, 12, 14, 20, 0, tzinfo=UTC)


def _item(nik: str, bb: int, idk: int = 501, pasien: dict | None = None, **extra) -> dict:
    # A complete identity by default, so the SIMPUS data gate stays out of the way.
    return {"id_kunjungan": idk, "tanggal": DAY.isoformat(), "bb": bb,
            "pasien": {"nik": nik, "nama_lengkap": "Uji", "alamat": "Jl. Uji",
                       "status": "menikah", **(pasien or {})}, **extra}


# ── hash (no DB) ────────────────────────────────────────────────────────────

def test_hash_ignores_fields_the_conversion_does_not_use():
    base = _item("3300000000000101", 60, kunjungan={"update_at": "2026-12-14 08:00:00"})
    later = _item("3300000000000101", 60, kunjungan={"update_at": "2026-12-15 09:30:00",
                                                     "tanggal_bayar": "2026-12-15"})
    assert simpus_mod.content_hash(base) == simpus_mod.content_hash(later)
    assert len(simpus_mod.content_hash(base)) == 64


def test_hash_is_none_when_conversion_fails(monkeypatch):
    def _boom(_item):
        raise ValueError("x")

    monkeypatch.setattr(simpus_mod, "simpus_to_asik", _boom)
    assert simpus_mod.content_hash(_item("1", 1)) is None


def test_merge_twin_shortcut_skips_a_reset_twin():
    from app.tasks import merge

    src = inspect.getsource(merge._merge_one_patient)
    shortcut = src[src.index("if not force and patient.match_group_id is not None"):]
    assert "Patient.merged_at.isnot(None)" in shortcut[:900]


# ── store_visits (DB) ───────────────────────────────────────────────────────

def _db_available() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(sa.text("SELECT content_hash FROM simpus_visits LIMIT 1"))
        return True
    except sa.exc.SQLAlchemyError:
        return False


@pytest.fixture
def db(monkeypatch):
    if not _db_available():
        pytest.skip("Postgres (migrated to 0047) not reachable")
    # Conversion = the "bb" key only, so a test controls what counts as a change.
    monkeypatch.setattr(simpus_mod, "simpus_to_asik", lambda it: {"Gizi": {"bb": it.get("bb")}})
    conn = engine.connect()
    trans = conn.begin()
    session = SessionLocal(bind=conn)
    session.commit = session.flush  # keep the outer transaction rollback-able
    try:
        yield session
    finally:
        session.close()
        trans.rollback()
        conn.close()


def _patient(db, pk_id, nik, *, match=MatchStatus.MATCHED, day=DAY, group=None, synced=True):
    p = Patient(
        puskesmas_id=pk_id, nik=nik, nama="Uji", match_status=match, filter_date=day,
        scraped_asik_data=encrypt_json({"x": 1}), merged_data=encrypt_json({"sections": {}}),
        merged_at=NOW, asik_synced_at=NOW if synced else None, match_group_id=group,
    )
    db.add(p)
    db.flush()
    return p


def _state(db, p):
    return db.execute(
        select(Patient.merged_at, Patient.asik_synced_at).where(Patient.id == p.id)
    ).one()


def _pk(db):
    pk = Puskesmas(name=f"uji-{uuid.uuid4()}")
    db.add(pk)
    db.flush()
    return pk.id


def test_corrected_visit_resets_merge_and_sync(db):
    pk = _pk(db)
    nik = "3300000000000102"
    p = _patient(db, pk, nik)
    simpus_mod.store_visits(db, pk, DAY, DAY, [_item(nik, 6)])
    db.execute(sa.update(Patient).where(Patient.id == p.id)
               .values(merged_at=NOW, asik_synced_at=NOW))  # merged + synced since

    res = simpus_mod.store_visits(db, pk, DAY, DAY, [_item(nik, 60)])  # 6 → 60 fixed

    assert res["patients_remerge"] == 1
    assert _state(db, p) == (None, None)


def test_unchanged_visit_resets_nothing(db):
    pk = _pk(db)
    nik = "3300000000000103"
    p = _patient(db, pk, nik)
    simpus_mod.store_visits(db, pk, DAY, DAY, [_item(nik, 60)])
    res = simpus_mod.store_visits(db, pk, DAY, DAY, [_item(nik, 60, extra_field="x")])
    assert res["patients_remerge"] == 0
    assert _state(db, p) == (NOW, NOW)


def test_unhashed_old_row_is_not_a_change(db):
    # Rows from before 0047 have NULL hash: the first pull only fills it.
    pk = _pk(db)
    nik = "3300000000000104"
    p = _patient(db, pk, nik)
    simpus_mod.store_visits(db, pk, DAY, DAY, [_item(nik, 6)])
    db.execute(sa.text("UPDATE simpus_visits SET content_hash = NULL WHERE puskesmas_id = :pk"),
               {"pk": pk})
    res = simpus_mod.store_visits(db, pk, DAY, DAY, [_item(nik, 60)])
    assert res["patients_remerge"] == 0
    assert _state(db, p) == (NOW, NOW)


def test_created_but_unmatched_row_keeps_its_sync_stamp(db):
    # Clearing a CREATE-d row's asik_synced_at would register it in ASIK again.
    pk = _pk(db)
    nik = "3300000000000105"
    simpus_mod.store_visits(db, pk, DAY, DAY, [_item(nik, 6)])
    db.execute(sa.update(Patient).where(Patient.puskesmas_id == pk, Patient.nik == nik)
               .values(asik_synced_at=NOW))
    res = simpus_mod.store_visits(db, pk, DAY, DAY, [_item(nik, 60)])
    assert res["patients_remerge"] == 0
    synced = db.scalar(select(Patient.asik_synced_at).where(
        Patient.puskesmas_id == pk, Patient.nik == nik))
    assert synced == NOW


def test_cross_date_twin_loses_merged_at_too(db):
    pk = _pk(db)
    nik = "3300000000000106"
    group = uuid.uuid4()
    p = _patient(db, pk, nik, group=group)
    twin = _patient(db, pk, nik, day=date(2026, 12, 20), group=group,
                    match=MatchStatus.ASIK_ONLY)
    simpus_mod.store_visits(db, pk, DAY, DAY, [_item(nik, 6)])
    db.execute(sa.update(Patient).where(Patient.id == p.id)
               .values(merged_at=NOW, asik_synced_at=NOW))
    simpus_mod.store_visits(db, pk, DAY, DAY, [_item(nik, 60)])
    assert _state(db, p) == (None, None)
    assert _state(db, twin) == (None, NOW)  # twin re-merges; its sync stamp is its own


def test_latest_visit_of_the_day_decides(db):
    # Same NIK + day, two visits: the merge uses the highest id_kunjungan, so a
    # change only in the lower one is not a correction.
    pk = _pk(db)
    nik = "3300000000000107"
    p = _patient(db, pk, nik)
    simpus_mod.store_visits(db, pk, DAY, DAY, [_item(nik, 6, idk=1), _item(nik, 60, idk=2)])
    res = simpus_mod.store_visits(db, pk, DAY, DAY, [_item(nik, 7, idk=1), _item(nik, 60, idk=2)])
    assert res["patients_remerge"] == 0
    assert _state(db, p) == (NOW, NOW)


def test_corrected_visit_releases_a_create_block(db):
    # already_served / dukcapil_invalid stop the daily CREATE retry until SIMPUS
    # changes the visit; then it gets one more try.
    pk = _pk(db)
    nik = "3300000000000108"
    simpus_mod.store_visits(db, pk, DAY, DAY, [_item(nik, 6)])
    db.execute(sa.update(Patient).where(Patient.puskesmas_id == pk, Patient.nik == nik)
               .values(asik_create_block="already_served",
                       asik_create_block_detail={"tempat": "X", "tanggal": "2026-08-10"}))

    def block():
        return db.scalar(select(Patient.asik_create_block).where(
            Patient.puskesmas_id == pk, Patient.nik == nik))

    def detail():
        return db.scalar(select(Patient.asik_create_block_detail).where(
            Patient.puskesmas_id == pk, Patient.nik == nik))

    res = simpus_mod.store_visits(db, pk, DAY, DAY, [_item(nik, 6, extra_field="x")])
    assert res["patients_create_retry"] == 0
    assert block() == "already_served"

    res = simpus_mod.store_visits(db, pk, DAY, DAY, [_item(nik, 60)])
    assert res["patients_create_retry"] == 1
    assert block() is None
    assert detail() is None  # the stale "where/when" goes with the block


def _block(db, pk, nik):
    return db.execute(select(Patient.asik_create_block, Patient.asik_create_block_detail).where(
        Patient.puskesmas_id == pk, Patient.nik == nik)).one()


def test_missing_address_or_status_holds_create_until_simpus_is_fixed(db):
    # Decided 2026-12-28: ASIK's registration requires both; never defaulted.
    pk = _pk(db)
    nik = "3300000000000109"
    res = simpus_mod.store_visits(db, pk, DAY, DAY, [
        _item(nik, 6, pasien={"alamat": "", "status": None})])
    assert res["patients_data_kurang"] == 1
    assert _block(db, pk, nik) == ("simpus_data_kurang",
                                   {"kurang": ["alamat", "status perkawinan"]})

    # Only the status fixed: still held, for the address alone.
    simpus_mod.store_visits(db, pk, DAY, DAY, [_item(nik, 6, pasien={"alamat": ""})])
    assert _block(db, pk, nik) == ("simpus_data_kurang", {"kurang": ["alamat"]})

    # RT/RW alone is an address ASIK accepts.
    res = simpus_mod.store_visits(db, pk, DAY, DAY, [
        _item(nik, 6, pasien={"alamat": "", "rt": "003", "rw": "001"})])
    assert res["patients_data_kurang"] == 0
    assert _block(db, pk, nik) == (None, None)


def test_data_gate_never_overwrites_a_register_answer(db):
    pk = _pk(db)
    nik = "3300000000000110"
    simpus_mod.store_visits(db, pk, DAY, DAY, [_item(nik, 6)])
    db.execute(sa.update(Patient).where(Patient.puskesmas_id == pk, Patient.nik == nik)
               .values(asik_create_block="already_served"))
    # Same conversion (bb unchanged) → no release; the gap must not replace the answer.
    simpus_mod.store_visits(db, pk, DAY, DAY, [_item(nik, 6, pasien={"status": None})])
    assert _block(db, pk, nik)[0] == "already_served"
    # A complete visit never clears a register answer either.
    simpus_mod.store_visits(db, pk, DAY, DAY, [_item(nik, 6)])
    assert _block(db, pk, nik)[0] == "already_served"


def test_newest_visit_of_the_day_decides(db):
    # Same rule as the merge (highest id_kunjungan per NIK and day).
    pk = _pk(db)
    nik = "3300000000000111"
    simpus_mod.store_visits(db, pk, DAY, DAY, [
        _item(nik, 6, idk=1, pasien={"alamat": ""}), _item(nik, 6, idk=2)])
    assert _block(db, pk, nik) == (None, None)
