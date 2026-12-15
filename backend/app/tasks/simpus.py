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

from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.celery_app import celery_app
from app.config import settings
from app.core.security import encrypt_json
from app.crud import simpus_visit as simpus_visit_crud
from app.database import SessionLocal
from app.integrations.simpus import fetch_ckg_visits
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


NOT_CONFIGURED_MSG = (
    "SIMPUS pull belum dikonfigurasi (SIMPUS_API_URL / SIMPUS_PULL_USERNAME / SIMPUS_PULL_TOKEN)"
)
NOT_LINKED_MSG = "Puskesmas belum terhubung ke SIMPUS (ID SIMPUS kosong)"


@celery_app.task(name="simpus.pull")
def pull(puskesmas_id: str, start_iso: str, end_iso: str) -> dict[str, Any]:
    """Pull [start, end] for one puskesmas with the service credential. RAISES on
    any failure (the cron SIMPUS step relies on it). The fetch — including the
    id_puskesmas echo check — completes before any write."""
    pid = uuid.UUID(puskesmas_id)
    start, end = date.fromisoformat(start_iso), date.fromisoformat(end_iso)
    if not settings.simpus_pull_configured:
        raise ValueError(NOT_CONFIGURED_MSG)
    db: Session = SessionLocal()
    try:
        simpus_id = db.scalar(
            select(Puskesmas.simpus_puskesmas_id).where(Puskesmas.id == pid)
        )
        if simpus_id is None:
            raise ValueError(f"{NOT_LINKED_MSG}: {pid}")
        items = fetch_ckg_visits(
            settings.SIMPUS_API_URL, settings.SIMPUS_PULL_USERNAME, settings.SIMPUS_PULL_TOKEN,
            simpus_id, start, end,
        )
        result = store_visits(db, pid, start, end, items)
        logger.info("simpus.pull %s %s..%s: %s", pid, start, end, result)
        return {"puskesmas_id": puskesmas_id, "start": start_iso, "end": end_iso, **result}
    finally:
        db.close()


@celery_app.task(name="simpus.pull_due")
def pull_due() -> int:
    """Daily: enqueue a pull of the last SIMPUS_PULL_DAYS days for every puskesmas
    linked to SIMPUS (simpus_puskesmas_id set). One task per puskesmas so one
    failure doesn't block the others. No-op (logged) while the service
    credential is unset. Returns how many were enqueued."""
    if not settings.simpus_pull_configured:
        logger.warning("simpus.pull_due skipped: %s", NOT_CONFIGURED_MSG)
        return 0
    today = datetime.now(ZoneInfo("Asia/Jakarta")).date()
    start = today - timedelta(days=max(settings.SIMPUS_PULL_DAYS, 1) - 1)
    db: Session = SessionLocal()
    try:
        ids = db.scalars(
            select(Puskesmas.id).where(Puskesmas.simpus_puskesmas_id.isnot(None))
        ).all()
    finally:
        db.close()
    for pid in ids:
        pull.delay(str(pid), start.isoformat(), today.isoformat())
    return len(ids)
