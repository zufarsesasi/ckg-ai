"""SIMPUS visit ↔ patient pairing used by the merge (crud/simpus_visit.py) and
the breadcrumb table the merge writes into ``epus_question``.

The pairing tests need a migrated Postgres (``simpus_visits``); they run in a
rolled-back transaction and self-skip when none is reachable.
"""

from __future__ import annotations

import uuid
from datetime import date
from types import SimpleNamespace

import pytest
import sqlalchemy as sa
from sqlalchemy import select

from app.core.security import encrypt_json
from app.crud import simpus_visit as crud
from app.database import SessionLocal, engine
from app.models.patient import MatchStatus, Patient
from app.models.puskesmas import Puskesmas
from app.models.simpus_visit import SimpusVisit
from app.services.epus_to_asik import EPUS_BREADCRUMBS
from app.services.simpus_to_asik import SIMPUS_BREADCRUMBS
from app.tasks.merge import _overwrite_epus_questions, _slugify_form


def _db_available() -> bool:
    try:
        with engine.connect() as conn:
            conn.execute(sa.text("SELECT 1 FROM simpus_visits LIMIT 1"))
        return True
    except sa.exc.SQLAlchemyError:
        return False


DAY = date(2026, 12, 14)


@pytest.fixture
def db():
    if not _db_available():
        pytest.skip("Postgres (migrated, simpus_visits) not reachable")
    conn = engine.connect()
    trans = conn.begin()
    session = SessionLocal(bind=conn)
    try:
        yield session
    finally:
        session.close()
        trans.rollback()
        conn.close()


def _seed(db, *, nik: str, match: MatchStatus, asik: bool, visits: list[tuple[str, date, int]]):
    pk = Puskesmas(name=f"uji-{uuid.uuid4()}")
    db.add(pk)
    db.flush()
    p = Patient(
        puskesmas_id=pk.id, nik=nik, nama="Uji", match_status=match, filter_date=DAY,
        scraped_asik_data=encrypt_json({"x": 1}) if asik else None,
    )
    db.add(p)
    for v_nik, v_day, idk in visits:
        db.add(SimpusVisit(
            puskesmas_id=pk.id, id_kunjungan=idk, nik=v_nik, nama="Uji", tanggal=v_day,
            data=encrypt_json({"id_kunjungan": idk}),
        ))
    db.flush()
    return p


def _status(db, p) -> tuple[MatchStatus, bool | None]:
    row = db.execute(
        select(Patient.match_status, Patient.epus_tandai_ckg).where(Patient.id == p.id)
    ).one()
    return row.match_status, row.epus_tandai_ckg


def _resync(db, p) -> None:
    crud.sync_match(db, p.puskesmas_id, keys=[(p.nik, DAY)])


def test_same_day_visit_matches_and_latest_visit_wins(db):
    p = _seed(db, nik="3300000000000001", match=MatchStatus.ASIK_ONLY, asik=True,
              visits=[("3300000000000001", DAY, 10), ("3300000000000001", DAY, 12)])
    _resync(db, p)
    assert _status(db, p) == (MatchStatus.MATCHED, True)
    from app.core.security import decrypt_json
    assert decrypt_json(crud.blobs_for_patients(db, [p.id])[p.id]) == {"id_kunjungan": 12}


def test_other_day_or_other_nik_does_not_pair(db):
    p = _seed(db, nik="3300000000000002", match=MatchStatus.ASIK_ONLY, asik=True,
              visits=[("3300000000000002", date(2026, 12, 13), 1), ("3300000000000009", DAY, 2)])
    _resync(db, p)
    assert _status(db, p) == (MatchStatus.ASIK_ONLY, None)
    assert crud.blobs_for_patients(db, [p.id]) == {}


def test_empty_nik_never_pairs(db):
    p = _seed(db, nik="", match=MatchStatus.ASIK_ONLY, asik=True, visits=[("", DAY, 1)])
    crud.sync_match(db, p.puskesmas_id, start=DAY, end=DAY)
    assert _status(db, p) == (MatchStatus.ASIK_ONLY, None)
    assert crud.blobs_for_patients(db, [p.id]) == {}


def test_removed_visit_demotes(db):
    p = _seed(db, nik="3300000000000003", match=MatchStatus.ASIK_ONLY, asik=True,
              visits=[("3300000000000003", DAY, 1)])
    _resync(db, p)
    assert _status(db, p)[0] == MatchStatus.MATCHED
    db.execute(sa.delete(SimpusVisit).where(SimpusVisit.puskesmas_id == p.puskesmas_id))
    crud.sync_match(db, p.puskesmas_id, start=DAY, end=DAY)
    assert _status(db, p) == (MatchStatus.ASIK_ONLY, None)


def test_asik_arriving_after_visit_matches(db):
    from app.crud import patient as patient_crud
    from app.models.scrape_job import ScrapeKind
    pk = Puskesmas(name=f"uji-{uuid.uuid4()}")
    db.add(pk)
    db.flush()
    db.add(SimpusVisit(puskesmas_id=pk.id, id_kunjungan=5, nik="3300000000000005",
                       nama="Uji", tanggal=DAY, data=encrypt_json({})))
    db.flush()
    patient_crud.upsert_from_scrape(
        db, pk.id, ScrapeKind.ASIK, "3300000000000005", "Uji", {"x": 1}, DAY.isoformat())
    row = db.execute(select(Patient.match_status, Patient.epus_tandai_ckg).where(
        Patient.puskesmas_id == pk.id)).one()
    assert (row.match_status, row.epus_tandai_ckg) == (MatchStatus.MATCHED, True)


def test_store_visits_pairs_window(db):
    from app.tasks.simpus import store_visits
    p = _seed(db, nik="3300000000000006", match=MatchStatus.ASIK_ONLY, asik=True, visits=[])
    item = {"id_kunjungan": 77, "tanggal": DAY.isoformat(),
            "pasien": {"nik": "3300000000000006", "nama_lengkap": "Uji"}}
    db.commit = db.flush  # keep the outer transaction rollback-able
    res = store_visits(db, p.puskesmas_id, DAY, DAY, [item])
    assert res["patients_resynced"] == 1
    assert _status(db, p) == (MatchStatus.MATCHED, True)
    store_visits(db, p.puskesmas_id, DAY, DAY, [])  # visit gone from SIMPUS
    assert _status(db, p) == (MatchStatus.ASIK_ONLY, None)


def test_store_visits_creates_row_for_simpus_only_visit_then_prunes(db):
    # Single entry: a CKG visit with no ASIK record still gets a patient row (the
    # CREATE step registers it), and the row is pruned when the visit disappears.
    from app.tasks.simpus import store_visits
    pk = Puskesmas(name=f"uji-{uuid.uuid4()}")
    db.add(pk)
    db.flush()
    item = {"id_kunjungan": 88, "tanggal": DAY.isoformat(),
            "pasien": {"nik": "3300000000000007", "nama_lengkap": "Uji Tujuh",
                       "tanggal_lahir": "1980-02-03"}}
    no_nik = {"id_kunjungan": 89, "tanggal": DAY.isoformat(), "pasien": {"nik": ""}}
    db.commit = db.flush
    res = store_visits(db, pk.id, DAY, DAY, [item, item | {"id_kunjungan": 90}, no_nik])
    assert res["patients_created"] == 1  # two visits same NIK/day → one row; no NIK → none
    row = db.execute(select(
        Patient.nama, Patient.match_status, Patient.epus_tandai_ckg, Patient.birth_date,
    ).where(Patient.puskesmas_id == pk.id)).one()
    assert row == ("Uji Tujuh", MatchStatus.EPUS_ONLY, True, date(1980, 2, 3))
    store_visits(db, pk.id, DAY, DAY, [item])  # idempotent
    assert db.scalar(select(sa.func.count()).select_from(Patient).where(
        Patient.puskesmas_id == pk.id)) == 1
    res = store_visits(db, pk.id, DAY, DAY, [])
    assert res["patients_pruned"] == 1
    assert db.scalar(select(sa.func.count()).select_from(Patient).where(
        Patient.puskesmas_id == pk.id)) == 0  # soft-deleted (auto-filtered)
    store_visits(db, pk.id, DAY, DAY, [item])  # visit back → row revived
    assert _status(db, SimpleNamespace(id=db.scalar(select(Patient.id).where(
        Patient.puskesmas_id == pk.id)))) == (MatchStatus.EPUS_ONLY, True)


def test_prune_keeps_rows_with_asik_data(db):
    from app.tasks.simpus import store_visits
    p = _seed(db, nik="3300000000000008", match=MatchStatus.ASIK_ONLY, asik=True, visits=[])
    db.commit = db.flush
    item = {"id_kunjungan": 91, "tanggal": DAY.isoformat(),
            "pasien": {"nik": "3300000000000008", "nama_lengkap": "Uji"}}
    store_visits(db, p.puskesmas_id, DAY, DAY, [item])
    res = store_visits(db, p.puskesmas_id, DAY, DAY, [])
    assert res["patients_pruned"] == 0
    assert _status(db, p) == (MatchStatus.ASIK_ONLY, None)


def test_asik_on_nearby_date_does_not_twin_with_simpus_only_row(db):
    from datetime import timedelta

    from app.crud import patient as patient_crud
    from app.models.scrape_job import ScrapeKind
    from app.tasks.simpus import store_visits
    pk = Puskesmas(name=f"uji-{uuid.uuid4()}")
    db.add(pk)
    db.flush()
    db.commit = db.flush
    item = {"id_kunjungan": 92, "tanggal": DAY.isoformat(),
            "pasien": {"nik": "3300000000000010", "nama_lengkap": "Uji"}}
    store_visits(db, pk.id, DAY, DAY, [item])
    patient_crud.upsert_from_scrape(db, pk.id, ScrapeKind.ASIK, "3300000000000010", "Uji",
                                    {"x": 1}, (DAY + timedelta(days=2)).isoformat())
    rows = db.execute(select(
        Patient.filter_date, Patient.match_status, Patient.match_group_id,
    ).where(Patient.puskesmas_id == pk.id).order_by(Patient.filter_date)).all()
    assert [(r.match_status, r.match_group_id) for r in rows] == [
        (MatchStatus.EPUS_ONLY, None), (MatchStatus.ASIK_ONLY, None)]


def test_epus_matched_row_unchanged_without_simpus(db):
    p = _seed(db, nik="3300000000000004", match=MatchStatus.MATCHED, asik=True, visits=[])
    db.execute(sa.update(Patient).where(Patient.id == p.id).values(
        scraped_epus_data=encrypt_json({}), epus_tandai_ckg=False))
    _resync(db, p)
    assert _status(db, p) == (MatchStatus.MATCHED, False)


# ─── breadcrumbs written into epus_question (pure) ────────────────────────


def _merged(form: str, key: str) -> dict:
    return {"sections": {_slugify_form(form): [{"merged_key": key, "epus_question": "llm"}]}}


def test_simpus_breadcrumbs_used_for_simpus_source():
    form, key = "Gizi (BB - TB - Lingkar Perut) Perempuan", "Berat Badan (Kg)"
    out = _overwrite_epus_questions(_merged(form, key), SIMPUS_BREADCRUMBS)
    assert out["sections"][_slugify_form(form)][0]["epus_question"] == "pemeriksaan.berat"


def test_form_simpus_does_not_fill_resolves_to_none():
    form = "Perilaku Merokok"  # EPUS fills it, SIMPUS deliberately does not
    key = next(iter(EPUS_BREADCRUMBS[form]))
    out = _overwrite_epus_questions(_merged(form, key), SIMPUS_BREADCRUMBS)
    assert out["sections"][_slugify_form(form)][0]["epus_question"] is None


def test_epus_default_unchanged():
    form, key = "Gizi (BB - TB - Lingkar Perut) Perempuan", "Berat Badan (Kg)"
    out = _overwrite_epus_questions(_merged(form, key))
    assert out["sections"][_slugify_form(form)][0]["epus_question"] == EPUS_BREADCRUMBS[form][key]


def test_patient_out_reports_simpus_source(db):
    # The detail page gates Merge / Create / the SIMPUS→ASIK preview on this flag:
    # a SIMPUS-only row has no scraped_epus_data, only a paired visit.
    from app.api.deps import Principal
    from app.api.routes.patients import get_patient
    admin = Principal(typ="admin", id=uuid.uuid4(), puskesmas_id=None)
    p = _seed(db, nik="3300000000000011", match=MatchStatus.EPUS_ONLY, asik=False,
              visits=[("3300000000000011", DAY, 111)])
    out = get_patient(p.id, db=db, principal=admin)
    assert (out.has_simpus_data, out.has_epus_data) == (True, False)
    q = _seed(db, nik="3300000000000012", match=MatchStatus.ASIK_ONLY, asik=True, visits=[])
    assert get_patient(q.id, db=db, principal=admin).has_simpus_data is False
