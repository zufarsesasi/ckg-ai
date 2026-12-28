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

import hashlib
import hmac
import json
import logging
import time
import uuid
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

from sqlalchemy import delete, func, or_, select, tuple_, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

from app.celery_app import celery_app
from app.config import settings
from app.core.security import encrypt_json
from app.crud import simpus_visit as simpus_visit_crud
from app.database import SessionLocal
from app.integrations.simpus import fetch_ckg_visits
from app.models.patient import MatchStatus, Patient
from app.models.puskesmas import Puskesmas
from app.models.simpus_visit import SimpusVisit
from app.services.simpus_to_asik import simpus_to_asik

logger = logging.getLogger(__name__)


def content_hash(item: dict[str, Any]) -> str | None:
    """HMAC of what this visit would send to ASIK (its simpus_to_asik
    conversion), keyed so the hash says nothing about the data. The raw item is
    NOT hashed: it carries fields unrelated to CKG (update_at, payment,
    PCare flags) that change on their own and would re-sync every patient.
    None when the conversion fails — never counted as a change."""
    try:
        converted = simpus_to_asik(item)
    except Exception:  # noqa: BLE001 — any payload must never fail the pull
        return None
    body = json.dumps(converted, sort_keys=True, ensure_ascii=False, default=str)
    key = settings.CRED_ENCRYPTION_KEY.encode()
    return hmac.new(key, body.encode(), hashlib.sha256).hexdigest()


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
        "content_hash": content_hash(item),
    }


def _effective_hashes(rows) -> dict[tuple[str, date], str | None]:
    """{(nik, tanggal): hash of the visit the merge uses} — the highest
    id_kunjungan per key, the same rule as crud.simpus_visit.blobs_for_patients."""
    best: dict[tuple[str, date], tuple[int, str | None]] = {}
    for idk, nik, tgl, h in rows:
        if nik and ((nik, tgl) not in best or idk > best[(nik, tgl)][0]):
            best[(nik, tgl)] = (idk, h)
    return {k: h for k, (_idk, h) in best.items()}


def _reset_corrected(db: Session, puskesmas_id: uuid.UUID, keys: set[tuple[str, date]]) -> int:
    """A corrected visit must reach ASIK again: clear merged_at + asik_synced_at
    on the paired MATCHED rows so the cron's NORMAL merge and sync pick them up
    (decided 2026-12-17). merged_data stays until the re-merge replaces it.
    Their cross-date twins lose merged_at too, so the merge's twin shortcut
    cannot copy the stale merge back. Non-MATCHED rows are left alone: CREATE
    converts the live visit itself, and clearing a created row's
    asik_synced_at would register the patient in ASIK a second time."""
    if not keys:
        return 0
    matched = (
        Patient.puskesmas_id == puskesmas_id,
        tuple_(Patient.nik, Patient.filter_date).in_(list(keys)),
        Patient.match_status == MatchStatus.MATCHED,
        Patient.merged_at.isnot(None),
        Patient.deleted_at.is_(None),
    )
    # Order matters: the paired rows are themselves in their group, so reset
    # them first (RETURNING their groups), then the twins.
    reset = db.execute(
        update(Patient)
        .where(*matched)
        .values(merged_at=None, asik_synced_at=None, updated_at=func.now())
        .returning(Patient.match_group_id)
        .execution_options(synchronize_session=False)
    ).scalars().all()
    groups = {g for g in reset if g is not None}
    if groups:
        db.execute(
            update(Patient)
            .where(Patient.match_group_id.in_(groups), Patient.merged_at.isnot(None),
                   Patient.deleted_at.is_(None))
            .values(merged_at=None, updated_at=func.now())
            .execution_options(synchronize_session=False)
        )
    return len(reset)


def _release_create_block(db: Session, puskesmas_id: uuid.UUID, keys: set[tuple[str, date]]) -> int:
    """A corrected visit gets one more CREATE try: clear asik_create_block (a
    previous already_served / dukcapil_invalid answer) on its rows — the same
    hash rule as _reset_corrected, so a pull that only refreshes unrelated
    SIMPUS fields never re-tries."""
    if not keys:
        return 0
    return db.execute(
        update(Patient)
        .where(
            Patient.puskesmas_id == puskesmas_id,
            tuple_(Patient.nik, Patient.filter_date).in_(list(keys)),
            Patient.asik_create_block.isnot(None),
            Patient.deleted_at.is_(None),
        )
        .values(asik_create_block=None, asik_create_block_detail=None, updated_at=func.now())
        .execution_options(synchronize_session=False)
    ).rowcount or 0


def _mark_simpus_data_gaps(
    db: Session, puskesmas_id: uuid.UUID, rows: list[dict[str, Any]], items: list[dict[str, Any]],
) -> int:
    """Hold CREATE for visits missing a field ASIK's registration requires
    (`skip.simpus_data_kurang`): asik_create_block = simpus_data_kurang with
    {"kurang": [...]}, and release rows whose visit is now complete. Re-judged
    on every pull, so it never needs the hash rule. Never overwrites a register
    answer (already_served / dukcapil_invalid). One UPDATE per distinct gap set
    (at most 3) plus one release — not per patient."""
    # Imported here: create_skip_reason → sync_failure_reason imports this module.
    from app.services import create_skip_reason as skip

    best: dict[tuple[str, date], tuple[int, dict[str, Any]]] = {}
    for r, it in zip(rows, items, strict=True):
        k = (r["nik"], r["tanggal"])
        if r["nik"] and (k not in best or r["id_kunjungan"] > best[k][0]):
            best[k] = (r["id_kunjungan"], it)
    gaps: dict[tuple[str, ...], list[tuple[str, date]]] = {}
    complete: list[tuple[str, date]] = []
    for k, (_idk, it) in best.items():
        kurang = tuple(skip.simpus_data_kurang(it))
        (gaps.setdefault(kurang, []) if kurang else complete).append(k)
    base = (
        Patient.puskesmas_id == puskesmas_id,
        Patient.deleted_at.is_(None),
    )
    held = 0
    for kurang, keys in gaps.items():
        held += db.execute(
            update(Patient)
            .where(*base, tuple_(Patient.nik, Patient.filter_date).in_(keys),
                   or_(Patient.asik_create_block.is_(None),
                       Patient.asik_create_block == skip.SIMPUS_DATA_KURANG_BLOCK))
            .values(asik_create_block=skip.SIMPUS_DATA_KURANG_BLOCK,
                    asik_create_block_detail={"kurang": list(kurang)}, updated_at=func.now())
            .execution_options(synchronize_session=False)
        ).rowcount or 0
    if complete:
        db.execute(
            update(Patient)
            .where(*base, tuple_(Patient.nik, Patient.filter_date).in_(complete),
                   Patient.asik_create_block == skip.SIMPUS_DATA_KURANG_BLOCK)
            .values(asik_create_block=None, asik_create_block_detail=None, updated_at=func.now())
            .execution_options(synchronize_session=False)
        )
    return held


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
    # Before-state of the window, to spot corrected visits (hash changed).
    before = _effective_hashes(db.execute(
        select(SimpusVisit.id_kunjungan, SimpusVisit.nik, SimpusVisit.tanggal,
               SimpusVisit.content_hash)
        .where(SimpusVisit.puskesmas_id == puskesmas_id,
               SimpusVisit.tanggal.between(start, end))
    ).all())
    after = _effective_hashes(
        (r["id_kunjungan"], r["nik"], r["tanggal"], r["content_hash"]) for r in rows
    )
    corrected = {
        k for k, h in after.items()
        if h is not None and before.get(k) is not None and before[k] != h
    }
    if rows:
        stmt = insert(SimpusVisit).values(rows)
        db.execute(stmt.on_conflict_do_update(
            constraint="uq_simpus_visits_puskesmas_kunjungan",
            set_={
                "nik": stmt.excluded.nik,
                "nama": stmt.excluded.nama,
                "tanggal": stmt.excluded.tanggal,
                "data": stmt.excluded.data,
                "content_hash": stmt.excluded.content_hash,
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
    remerge = _reset_corrected(db, puskesmas_id, corrected)
    create_retry = _release_create_block(db, puskesmas_id, corrected)
    # After the release: a corrected visit still missing a field is held again.
    data_gaps = _mark_simpus_data_gaps(db, puskesmas_id, rows, items)
    db.commit()
    return {
        "stored": len(rows), "removed": removed or 0, "patients_created": created,
        "patients_pruned": pruned, "patients_resynced": paired,
        "patients_remerge": remerge, "patients_create_retry": create_retry,
        "patients_data_kurang": data_gaps,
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
        t0 = time.monotonic()
        try:
            items = fetch_ckg_visits(
                settings.SIMPUS_API_URL, settings.SIMPUS_PULL_USERNAME, settings.SIMPUS_PULL_TOKEN,
                simpus_id, start, end,
            )
        except Exception as e:
            # Credential mismatch / unlisted puskesmas / SIMPUS down show up here first.
            logger.warning(
                "simpus.pull %s (SIMPUS id_puskesmas=%s) %s..%s: fetch failed after %.1fs: %s",
                pid, simpus_id, start, end, time.monotonic() - t0, e,
            )
            raise
        fetched_s = time.monotonic() - t0
        result = store_visits(db, pid, start, end, items)
        logger.info(
            "simpus.pull %s (SIMPUS id_puskesmas=%s) %s..%s: fetched %d in %.1fs, stored in %.1fs: %s",
            pid, simpus_id, start, end, len(items), fetched_s,
            time.monotonic() - t0 - fetched_s, result,
        )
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
    logger.info("simpus.pull_due: enqueued %d puskesmas, %s..%s", len(ids), start, today)
    return len(ids)
