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

from sqlalchemy import and_, case, cast, exists, select, tuple_, update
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
