"""Pull SIMPUS CKG visits from SIDAK-BE into `simpus_visits` (raw mirror).

SIMPUS replaces ePuskesmas (single entry: staff enter in SIMPUS only). After
storing, every visit gets a patient row (`ensure_patient_rows`; the cron CREATE
step registers rows ASIK lacks), orphaned rows are pruned, and the window is
re-paired (`sync_match`): an ASIK row with a same-day visit becomes MATCHED +
tandai CKG. Merge converts the visit via
`app/services/simpus_to_asik.py`. Registries / dashboards still read the EPUS
blob (stage 3 of the migration).

A pull for [start, end] makes the mirror for that window equal to what SIMPUS
returns: upsert every returned visit, delete rows in the window SIMPUS no longer
returns (CKG flag removed / no longer terlayani). The fetch completes before any
write, so a failed fetch changes nothing.
"""

import logging
import uuid
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, load_only

from app.celery_app import celery_app
from app.config import settings
from app.core.security import decrypt_cred, encrypt_json
from app.crud import simpus_visit as simpus_visit_crud
from app.database import SessionLocal
from app.integrations.simpus import fetch_ckg_pull
from app.models.puskesmas import Puskesmas
from app.models.simpus_visit import SimpusVisit

logger = logging.getLogger(__name__)


def _row(puskesmas_id: uuid.UUID, item: dict[str, Any]) -> dict[str, Any]:
    pasien = item.get("pasien") or {}
    return {
        "id": uuid.uuid4(),
        "puskesmas_id": puskesmas_id,
        "id_kunjungan": int(item["id_kunjungan"]),
        "nik": (pasien.get("nik") or "").strip()[:32],
        "nama": (pasien.get("nama_lengkap") or "").strip()[:255],
        "tanggal": date.fromisoformat(item["tanggal"]),
        "data": encrypt_json(item),
    }


def _birth_date(item: dict[str, Any]) -> date | None:
    raw = ((item.get("pasien") or {}).get("tanggal_lahir") or "")[:10]
    try:
        return date.fromisoformat(raw)
    except ValueError:  # "", "0000-00-00", junk
        return None


def store_visits(
    db: Session, puskesmas_id: uuid.UUID, start: date, end: date, items: list[dict[str, Any]],
) -> dict[str, int]:
    """Make the mirror for (puskesmas, [start, end]) equal to `items`. Commits."""
    rows = [_row(puskesmas_id, it) for it in items]
    if rows:
        stmt = insert(SimpusVisit).values(rows)
        db.execute(stmt.on_conflict_do_update(
            constraint="uq_simpus_visits_puskesmas_kunjungan",
            set_={
                "nik": stmt.excluded.nik,
                "nama": stmt.excluded.nama,
                "tanggal": stmt.excluded.tanggal,
                "data": stmt.excluded.data,
                "updated_at": func.now(),
            },
        ))
    removed = db.execute(
        delete(SimpusVisit).where(
            SimpusVisit.puskesmas_id == puskesmas_id,
            SimpusVisit.tanggal.between(start, end),
            SimpusVisit.id_kunjungan.not_in([r["id_kunjungan"] for r in rows]),
        )
    ).rowcount
    # Single entry: every visit gets a patient row (CREATE registers it into ASIK
    # when ASIK has none); rows whose visit vanished are pruned; then re-pair.
    created = simpus_visit_crud.ensure_patient_rows(db, puskesmas_id, [
        (r["nik"], r["nama"], r["tanggal"], _birth_date(it)) for r, it in zip(rows, items, strict=True)
    ])
    pruned = simpus_visit_crud.prune_orphans(db, puskesmas_id, start, end)
    paired = simpus_visit_crud.sync_match(db, puskesmas_id, start=start, end=end)
    db.commit()
    return {
        "stored": len(rows), "removed": removed or 0, "patients_created": created,
        "patients_pruned": pruned, "patients_resynced": paired,
    }


def record_simpus_puskesmas_id(
    db: Session, puskesmas_id: uuid.UUID, current: int | None, reported: int | None,
) -> None:
    """Persist SIMPUS' id_puskesmas (the SSO launch token's puskesmas_id must
    match it). Set only when unset; never overwrite a different value; a unique
    conflict with another puskesmas is logged and skipped. Never raises for
    those cases — the pull itself has already succeeded. Commits."""
    if reported is None or reported == current:
        return
    if current is not None:
        logger.error(
            "simpus.pull %s: SIMPUS reports id_puskesmas=%s but %s is stored; not overwriting",
            puskesmas_id, reported, current,
        )
        return
    try:
        db.execute(
            update(Puskesmas)
            .where(
                Puskesmas.id == puskesmas_id,
                Puskesmas.simpus_puskesmas_id.is_(None),
                Puskesmas.deleted_at.is_(None),
            )
            .values(simpus_puskesmas_id=reported)
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        logger.error(
            "simpus.pull %s: id_puskesmas=%s already belongs to another puskesmas; skipped",
            puskesmas_id, reported,
        )


@celery_app.task(name="simpus.pull")
def pull(puskesmas_id: str, start_iso: str, end_iso: str) -> dict[str, Any]:
    pid = uuid.UUID(puskesmas_id)
    start, end = date.fromisoformat(start_iso), date.fromisoformat(end_iso)
    db: Session = SessionLocal()
    try:
        p = db.scalar(
            select(Puskesmas)
            .options(load_only(
                Puskesmas.id, Puskesmas.simpus_api_url, Puskesmas.simpus_cred,
                Puskesmas.simpus_puskesmas_id,
            ))
            .where(Puskesmas.id == pid)
        )
        if p is None or not p.simpus_api_url or p.simpus_cred is None:
            raise ValueError(f"puskesmas {pid} has no SIMPUS URL/credential")
        current_simpus_id = p.simpus_puskesmas_id
        cred = decrypt_cred(p.simpus_cred)
        items, simpus_id = fetch_ckg_pull(
            p.simpus_api_url, cred["email"], cred["password"], start, end
        )
        result = store_visits(db, pid, start, end, items)
        record_simpus_puskesmas_id(db, pid, current_simpus_id, simpus_id)
        logger.info("simpus.pull %s %s..%s: %s", pid, start, end, result)
        return {"puskesmas_id": puskesmas_id, "start": start_iso, "end": end_iso, **result}
    finally:
        db.close()


@celery_app.task(name="simpus.pull_due")
def pull_due() -> int:
    """Daily: enqueue a pull of the last SIMPUS_PULL_DAYS days for every puskesmas
    with a SIMPUS URL + credential. One task per puskesmas so one failure (bad
    token, host down) doesn't block the others. Returns how many were enqueued."""
    today = datetime.now(ZoneInfo("Asia/Jakarta")).date()
    start = today - timedelta(days=max(settings.SIMPUS_PULL_DAYS, 1) - 1)
    db: Session = SessionLocal()
    try:
        ids = db.scalars(
            select(Puskesmas.id).where(
                Puskesmas.simpus_api_url.isnot(None), Puskesmas.simpus_cred.isnot(None),
            )
        ).all()
    finally:
        db.close()
    for pid in ids:
        pull.delay(str(pid), start.isoformat(), today.isoformat())
    return len(ids)
