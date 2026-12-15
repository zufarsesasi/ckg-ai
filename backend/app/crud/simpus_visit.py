"""SIMPUS visit ↔ patient pairing.

A ``patients`` row pairs with a mirrored SIMPUS visit on the same
(puskesmas, NIK, date): ``simpus_visits.tanggal == patients.filter_date``.
Exact date only (EPUS pairing tolerated ±MATCH_WINDOW_DAYS; SIMPUS does not).
An empty NIK (the column default) never pairs.

SIMPUS replaces ePuskesmas in this fork (EPUS code is kept only as a
reference), so a pair is a real match: :func:`sync_match` writes
``match_status = MATCHED`` and ``epus_tandai_ckg = TRUE`` (the pull only mirrors
``is_ckg = 1`` visits) onto the patient row, and every existing
``MATCHED`` / "tandai CKG" consumer sees SIMPUS patients unchanged. It runs
after a SIMPUS pull window is stored and after each ASIK row is ingested, so
arrival order does not matter and a removed visit demotes the row again.
"""

from __future__ import annotations

import uuid
from collections.abc import Iterable
from datetime import date

from sqlalchemy import and_, case, cast, exists, func, select, tuple_, update
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session
from sqlalchemy.sql.elements import ColumnElement

from app.models.patient import MatchStatus, Patient
from app.models.simpus_visit import SimpusVisit


def _pairs():
    return and_(
        SimpusVisit.puskesmas_id == Patient.puskesmas_id,
        SimpusVisit.nik == Patient.nik,
        SimpusVisit.nik != "",
        SimpusVisit.tanggal == Patient.filter_date,
    )


def has_simpus_visit() -> ColumnElement[bool]:
    return exists().where(_pairs())


def sync_match(
    db: Session,
    puskesmas_id: uuid.UUID,
    *,
    keys: Iterable[tuple[str, date]] | None = None,
    start: date | None = None,
    end: date | None = None,
) -> int:
    """Recompute ``match_status`` / ``epus_tandai_ckg`` in ONE UPDATE for the
    patient rows of ``puskesmas_id`` selected by ``keys`` ((nik, filter_date)
    pairs) or by the ``[start, end]`` filter_date window. Returns rows touched.
    Caller commits."""
    sv = has_simpus_visit()
    paired = Patient.scraped_epus_data.isnot(None) | sv
    status_t = Patient.match_status.type
    stmt = (
        update(Patient)
        .where(Patient.puskesmas_id == puskesmas_id, Patient.deleted_at.is_(None))
        .values(
            match_status=case(
                (and_(Patient.scraped_asik_data.isnot(None), paired),
                 cast(MatchStatus.MATCHED, status_t)),
                (Patient.scraped_asik_data.isnot(None), cast(MatchStatus.ASIK_ONLY, status_t)),
                else_=cast(MatchStatus.EPUS_ONLY, status_t),
            ),
            # SIMPUS mirrors only is_ckg=1 visits → a pair is "tandai CKG".
            # Without a pair, keep an EPUS-derived flag; else clear it.
            epus_tandai_ckg=case(
                (sv, True),
                (Patient.scraped_epus_data.isnot(None), Patient.epus_tandai_ckg),
                else_=None,
            ),
        )
        .execution_options(synchronize_session=False)
    )
    if keys is not None:
        key_list = [(n, d) for n, d in keys if n]
        if not key_list:
            return 0
        stmt = stmt.where(tuple_(Patient.nik, Patient.filter_date).in_(key_list))
    elif start is not None and end is not None:
        stmt = stmt.where(Patient.filter_date.between(start, end))
    else:
        raise ValueError("sync_match needs keys or a start/end window")
    return db.execute(stmt).rowcount or 0


def ensure_patient_rows(
    db: Session,
    puskesmas_id: uuid.UUID,
    visits: Iterable[tuple[str, str, date, date | None]],
) -> int:
    """Single entry: a SIMPUS CKG visit needs a ``patients`` row even when ASIK
    has no record yet — that row is what the CREATE step registers into ASIK and
    what the monitoring pages list. ``visits`` = (nik, nama, tanggal, birth_date).

    Inserts one row (ruangan "", ``EPUS_ONLY`` = "source only"; ``sync_match``
    then sets the real status) per (nik, tanggal) that has no live row, in ONE
    statement. A soft-deleted row on the same key is revived instead (the
    unique key is not partial). Empty NIKs are skipped — they cannot be
    registered. Returns rows inserted or revived. Caller commits."""
    wanted: dict[tuple[str, date], tuple[str, date | None]] = {}
    for nik, nama, tgl, birth in visits:
        if nik:
            wanted.setdefault((nik, tgl), (nama, birth))
    if not wanted:
        return 0
    live = set(db.execute(
        select(Patient.nik, Patient.filter_date).where(
            Patient.puskesmas_id == puskesmas_id,
            tuple_(Patient.nik, Patient.filter_date).in_(list(wanted)),
        )
    ).tuples())
    rows = [
        {"id": uuid.uuid4(), "puskesmas_id": puskesmas_id, "nik": nik, "nama": nama,
         "match_status": MatchStatus.EPUS_ONLY, "filter_date": tgl, "ruangan": "",
         "birth_date": birth}
        for (nik, tgl), (nama, birth) in wanted.items() if (nik, tgl) not in live
    ]
    if not rows:
        return 0
    stmt = pg_insert(Patient).values(rows)
    stmt = stmt.on_conflict_do_update(
        constraint="uq_patient_puskesmas_nik_date_ruangan",
        set_={"deleted_at": None, "updated_at": func.now()},
        where=Patient.deleted_at.isnot(None),
    )
    # rowcount is -1 for a multi-row INSERT here; count the RETURNING rows instead.
    return len(db.execute(stmt.returning(Patient.id)).all())


def prune_orphans(db: Session, puskesmas_id: uuid.UUID, start: date, end: date) -> int:
    """Soft-delete rows in [start, end] that only existed for a SIMPUS visit that
    is gone (CKG flag removed / visit cancelled): no ASIK data, no EPUS data, no
    merge, never synced, and no SIMPUS visit left. Caller commits."""
    return db.execute(
        update(Patient)
        .where(
            Patient.puskesmas_id == puskesmas_id,
            Patient.filter_date.between(start, end),
            Patient.deleted_at.is_(None),
            Patient.scraped_asik_data.is_(None),
            Patient.scraped_epus_data.is_(None),
            Patient.merged_data.is_(None),
            Patient.asik_synced_at.is_(None),
            ~has_simpus_visit(),
        )
        .values(deleted_at=func.now())
        .execution_options(synchronize_session=False)
    ).rowcount or 0


def blobs_for_patients(db: Session, patient_ids: Iterable[uuid.UUID]) -> dict[uuid.UUID, bytes]:
    """{patient_id: encrypted visit data} in ONE query. Several visits on the
    same day → the highest ``id_kunjungan`` (the latest registration)."""
    ids = list(patient_ids)
    if not ids:
        return {}
    rows = db.execute(
        select(Patient.id, SimpusVisit.id_kunjungan, SimpusVisit.data)
        .join(SimpusVisit, _pairs())
        .where(Patient.id.in_(ids))
    ).all()
    best: dict[uuid.UUID, tuple[int, bytes]] = {}
    for pid, idk, data in rows:
        if pid not in best or idk > best[pid][0]:
            best[pid] = (idk, data)
    return {pid: data for pid, (_idk, data) in best.items()}
