"""Puskesmas staff (typ "user") self-service: the only writes a petugas may do.

Petugas are read-only everywhere else (CLAUDE.md §7.15). Three deliberate
exceptions, all on their OWN puskesmas:
- set / replace / clear the ASIK credential, WRITE-ONLY — no route here ever
  returns the stored value (admins: /puskesmas/{id}/credentials/asik); plus
  "Cek kredensial" (decided 2026-12-17), the ONE ASIK action a petugas may
  trigger: a rate-limited, login-only check, never automatic, that never trips
  the ASIK login breaker (app/services/asik_cred_check.py);
- the daily schedule (cron config) in plain fields — on/off, time, fill ASIK,
  register new patients (admins: /admin/puskesmas/{id}/cron-config, which also
  owns merge mode / lookback / offset / backfills / run-now / delete);
- the ASIK default alamat (the 4-level domicile the create-patient flow uses),
  pre-filled / suggested from the SIMPUS wilayah (admins: PATCH /puskesmas/{id}).
The puskesmas comes from the token's user row, never from the URL. Admin tokens
are refused (403).
"""

import json
import logging
import time
import uuid

import redis.asyncio as aioredis
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, load_only

from app.api.deps import get_current_user_id, get_current_user_id_from_query, get_db
from app.api.routes.cron_config import apply_cron_config_update
from app.celery_app import celery_app
from app.config import settings
from app.core.rate_limit import redis_client
from app.crud import cron_config as cron_config_crud
from app.crud import puskesmas as crud
from app.models.cron_backfill import CronBackfill, CronBackfillStatus
from app.models.cron_config import CronConfig, CronMergeMode, CronSyncMode
from app.models.cron_run import CronRun, CronRunStatus, CronStep
from app.models.puskesmas import Puskesmas
from app.models.user import User
from app.schemas.cron_config import CronConfigUpdate, JadwalIn, JadwalOut, ProsesTerakhir
from app.schemas.puskesmas import (
    AlamatDefaultOut,
    AsikAlamatSaran,
    AsikCredIn,
    AsikCredStatus,
    AsikDefaultAlamat,
    CredIn,
)
from app.services import asik_cred_check as cred_check
from app.services import asik_login_breaker as breaker
from app.services.asik_alamat_resolver import resolve as resolve_alamat
from app.services.sync_failure_reason import CRON_CANCELLED_REASON, cron_failure_reason

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/me", tags=["me"])


def _staff_puskesmas(db: Session, user_id: uuid.UUID) -> tuple[uuid.UUID, str]:
    """(puskesmas_id, audit label) of the calling staff user. The join refuses
    a soft-deleted user or puskesmas (auto soft-delete filter on both)."""
    row = db.execute(
        select(Puskesmas.id, User.full_name, User.username)
        .select_from(User)
        .join(User.puskesmas)
        .where(User.id == user_id)
    ).one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Akun tidak terhubung ke puskesmas.")
    puskesmas_id, full_name, username = row
    return puskesmas_id, (full_name or username or str(user_id))


def _status_row(db: Session, puskesmas_id: uuid.UUID) -> dict:
    row = breaker.status_row(db, puskesmas_id)
    if row is None:  # soft-deleted between the two reads
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Akun tidak terhubung ke puskesmas.")
    return row


def _status(db: Session, puskesmas_id: uuid.UUID) -> AsikCredStatus:
    row = _status_row(db, puskesmas_id)
    last = cred_check.public_state(cred_check.read_state(redis_client(), puskesmas_id))
    return AsikCredStatus(**row, last_check=last)


def _load_for_write(db: Session, puskesmas_id: uuid.UUID) -> Puskesmas:
    # Only the PK: the credential is overwritten, never read.
    obj = db.scalar(
        select(Puskesmas).options(load_only(Puskesmas.id)).where(Puskesmas.id == puskesmas_id)
    )
    if obj is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Akun tidak terhubung ke puskesmas.")
    return obj


@router.get("/puskesmas/asik-credential", response_model=AsikCredStatus)
def get_my_asik_credential(
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> AsikCredStatus:
    puskesmas_id, _ = _staff_puskesmas(db, user_id)
    return _status(db, puskesmas_id)


@router.put("/puskesmas/asik-credential", response_model=AsikCredStatus)
def set_my_asik_credential(
    data: AsikCredIn,
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> AsikCredStatus:
    puskesmas_id, label = _staff_puskesmas(db, user_id)
    obj = _load_for_write(db, puskesmas_id)
    crud.set_cred(
        db, obj, "asik", CredIn(email=data.email, password=data.password), updated_by=label
    )
    logger.info("me: ASIK credential set for puskesmas %s by user %s", puskesmas_id, user_id)
    return _status(db, puskesmas_id)


@router.delete("/puskesmas/asik-credential", response_model=AsikCredStatus)
def clear_my_asik_credential(
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> AsikCredStatus:
    puskesmas_id, label = _staff_puskesmas(db, user_id)
    obj = _load_for_write(db, puskesmas_id)
    crud.clear_cred(db, obj, "asik", updated_by=label)
    logger.info("me: ASIK credential cleared for puskesmas %s by user %s", puskesmas_id, user_id)
    return _status(db, puskesmas_id)


# ─────────────────────── credential check ("Cek kredensial") ──────────────────


@router.post("/puskesmas/asik-credential/check", response_model=AsikCredStatus)
def start_my_asik_credential_check(
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> AsikCredStatus:
    """Start one login-only ASIK check of the stored credential. Guards in
    this order (the rate-limit slot is taken last, so a refusal never burns
    it): no credential, paused, already running, an ASIK job of this puskesmas
    pending / running, 1 per 5 min per puskesmas."""
    puskesmas_id, label = _staff_puskesmas(db, user_id)

    def refuse(code: int, reason: str, msg: str) -> HTTPException:
        logger.info("me: credential check refused for puskesmas %s: %s", puskesmas_id, reason)
        return HTTPException(code, msg)

    row = _status_row(db, puskesmas_id)
    if not row["has_credential"]:
        raise refuse(status.HTTP_409_CONFLICT, "no credential", cred_check.MSG_NO_CRED)
    if row["paused_at"] is not None:
        raise refuse(status.HTTP_409_CONFLICT, "ASIK login paused", cred_check.MSG_PAUSED)
    rc = redis_client()
    current = cred_check.read_state(rc, puskesmas_id)
    if current is not None and current["status"] == cred_check.RUNNING:
        raise refuse(status.HTTP_409_CONFLICT, "already running", cred_check.MSG_ALREADY_RUNNING)
    # A fresh login would kick a running ASIK job's session.
    if cred_check.asik_job_running(db, puskesmas_id):
        raise refuse(status.HTTP_409_CONFLICT, "ASIK job pending/running", cred_check.MSG_ASIK_BUSY)
    rate_key = cred_check.rate_key(puskesmas_id)
    if not rc.set(rate_key, "1", nx=True, ex=cred_check.RATE_LIMIT_SECONDS):
        ttl = rc.ttl(rate_key)
        logger.info("me: credential check refused for puskesmas %s: rate limited", puskesmas_id)
        raise HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS,
            cred_check.msg_rate_limited(ttl if ttl and ttl > 0 else cred_check.RATE_LIMIT_SECONDS),
        )
    check_id = uuid.uuid4().hex
    state = {
        "check_id": check_id, "status": cred_check.RUNNING, "message": cred_check.MSG_RUNNING,
        "checked_at": cred_check.now_iso(), "checked_by": label,
    }
    state_key = cred_check.state_key(puskesmas_id)
    rc.set(state_key, json.dumps(state), ex=cred_check.RUNNING_TTL_SECONDS)
    try:
        celery_app.send_task(
            "asik_cred.check",
            args=[str(puskesmas_id), check_id, label],
            expires=cred_check.TASK_EXPIRES_SECONDS,
        )
    except Exception as exc:
        logger.warning("me: failed to enqueue credential check for puskesmas %s: %s", puskesmas_id, exc)
        rc.delete(state_key, rate_key)
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE, "Pengecekan belum bisa dimulai. Coba lagi nanti."
        ) from exc
    logger.info("me: credential check %s started for puskesmas %s by user %s", check_id, puskesmas_id, user_id)
    return AsikCredStatus(**row, last_check=cred_check.public_state(state))


@router.get("/puskesmas/asik-credential/check/stream")
async def stream_my_asik_credential_check(
    user_id: uuid.UUID = Depends(get_current_user_id_from_query),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """SSE: ``event: state`` frames carrying the AsikCredCheck JSON (or null).
    Sends the current state at once and closes on a terminal one."""
    puskesmas_id, _ = _staff_puskesmas(db, user_id)
    chan = cred_check.stream_chan(puskesmas_id)
    key = cred_check.state_key(puskesmas_id)

    def frame(state: dict | None) -> str:
        return f"event: state\ndata: {json.dumps(state)}\n\n"

    async def event_gen():
        KEEPALIVE_S = 15.0
        client = aioredis.from_url(settings.REDIS_URL, decode_responses=True)
        try:
            pubsub = client.pubsub()
            # Subscribe BEFORE reading the state: a verdict published in
            # between is then still delivered.
            await pubsub.subscribe(chan)
            try:
                state = cred_check.public_state(cred_check.parse_state(await client.get(key)))
                yield frame(state)
                if state is None or state["status"] in cred_check.TERMINAL:
                    return
                last = time.monotonic()
                while True:
                    msg = await pubsub.get_message(ignore_subscribe_messages=True, timeout=1.0)
                    if msg is not None and isinstance(msg.get("data"), str):
                        try:
                            state = json.loads(msg["data"])
                        except ValueError:
                            state = None
                        if isinstance(state, dict) and state.get("status") in cred_check.TERMINAL:
                            yield frame(state)
                            return
                    now = time.monotonic()
                    if now - last >= KEEPALIVE_S:
                        last = now
                        # Re-read (Redis, not Postgres): a missed publish, or a
                        # "running" that expired because the task was dropped.
                        state = cred_check.public_state(
                            cred_check.parse_state(await client.get(key))
                        )
                        if state is None:
                            yield frame({
                                "status": cred_check.FAILED, "message": cred_check.MSG_LOST,
                                "checked_at": cred_check.now_iso(), "checked_by": None,
                            })
                            return
                        if state["status"] in cred_check.TERMINAL:
                            yield frame(state)
                            return
                        yield ": keepalive\n\n"
            finally:
                await pubsub.unsubscribe(chan)
                await pubsub.close()
        finally:
            await client.aclose()

    return StreamingResponse(event_gen(), media_type="text/event-stream")


# ─────────────────────────── schedule (jadwal) ───────────────────────────────

# Shown when the puskesmas has no cron config yet (same as an auto-provisioned one).
_JADWAL_DEFAULT_JAM = 20
_JADWAL_DEFAULT_MENIT = 0


def jadwal_sync_mode(isi_asik: bool, current: CronSyncMode | None) -> CronSyncMode | None:
    """sync_mode to write for the petugas' isi_asik switch; None = keep. Never
    downgrades an admin's FORCE_RESYNC: only OFF → NORMAL when switched on."""
    if not isi_asik:
        return CronSyncMode.OFF
    if current is None or current is CronSyncMode.OFF:
        return CronSyncMode.NORMAL
    return None


_PROSES_STATUS = {
    CronBackfillStatus.PENDING: "berjalan",
    CronBackfillStatus.RUNNING: "berjalan",
    CronBackfillStatus.SUCCESS: "berhasil",
    CronBackfillStatus.FAILED: "gagal",
    CronBackfillStatus.CANCELLED: "dibatalkan",
}
_LANGKAH = {
    CronStep.SIMPUS: "Mengambil data SIMPUS",
    CronStep.ASIK: "Membaca data ASIK",
    CronStep.MERGE: "Menggabungkan data",
    CronStep.SYNC: "Mengisi ASIK",
    CronStep.CREATE: "Mendaftarkan pasien baru",
}


def _proses_terakhir(db: Session, cfg: CronConfig) -> ProsesTerakhir | None:
    """The latest SCHEDULED run: the backfill dispatch_due spawned for this
    config (admin backfills have cron_config_id NULL; run-now makes no
    backfill — both ignored). Two queries at most: the backfill, and only when
    it failed, the step its failed run stopped at."""
    bf = db.scalar(
        select(CronBackfill)
        .options(load_only(
            CronBackfill.id, CronBackfill.status, CronBackfill.started_at,
            CronBackfill.finished_at, CronBackfill.failed_date, CronBackfill.error_message,
        ))
        .where(CronBackfill.cron_config_id == cfg.id, CronBackfill.triggered_by_id.is_(None))
        .order_by(CronBackfill.created_at.desc())
        .limit(1)
    )
    if bf is None:
        return None
    out = ProsesTerakhir(
        status=_PROSES_STATUS[bf.status], mulai=bf.started_at, selesai=bf.finished_at,
    )
    if bf.status is CronBackfillStatus.CANCELLED:
        out.alasan = CRON_CANCELLED_REASON
    elif bf.status is CronBackfillStatus.FAILED:
        # mark_failed clears current_cron_run_id: find the failed run by backfill.
        step = db.scalar(
            select(CronRun.failed_step)
            .where(CronRun.cron_backfill_id == bf.id, CronRun.status == CronRunStatus.FAILED)
            .order_by(CronRun.created_at.desc())
            .limit(1)
        )
        out.tanggal_gagal = bf.failed_date
        out.langkah_gagal = _LANGKAH.get(step) if step else None
        out.alasan = cron_failure_reason(step, bf.error_message)
    return out


def _jadwal_out(db: Session, puskesmas_id: uuid.UUID, cfg: CronConfig | None) -> JadwalOut:
    row = db.execute(
        select(
            Puskesmas.asik_cred.isnot(None),  # never load the blob
            Puskesmas.asik_login_paused_at,
            Puskesmas.asik_default_alamat,
        ).where(Puskesmas.id == puskesmas_id)
    ).one_or_none()
    if row is None:  # soft-deleted between the two reads
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Akun tidak terhubung ke puskesmas.")
    has_cred, paused_at, alamat = row
    prereq = {
        "kredensial_asik_terisi": bool(has_cred),
        "login_asik_dijeda": paused_at is not None,
        # Truthiness like the create batch (a JSON null / {} is "not set").
        "alamat_default_terisi": bool(alamat),
    }
    if cfg is None:
        return JadwalOut(
            ada=False, aktif=False, jam=_JADWAL_DEFAULT_JAM, menit=_JADWAL_DEFAULT_MENIT,
            isi_asik=False, daftarkan_pasien_baru=False, next_run_at=None,
            last_fired_at=None, **prereq,
        )
    return JadwalOut(
        ada=True, aktif=cfg.enabled, jam=cfg.hour, menit=cfg.minute,
        isi_asik=cfg.sync_mode is not CronSyncMode.OFF,
        daftarkan_pasien_baru=cfg.create_new,
        next_run_at=cfg.next_run_at, last_fired_at=cfg.last_fired_at, **prereq,
        proses_terakhir=_proses_terakhir(db, cfg),
    )


@router.get("/puskesmas/jadwal", response_model=JadwalOut)
def get_my_jadwal(
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> JadwalOut:
    puskesmas_id, _ = _staff_puskesmas(db, user_id)
    return _jadwal_out(db, puskesmas_id, cron_config_crud.get_by_puskesmas(db, puskesmas_id))


@router.put("/puskesmas/jadwal", response_model=JadwalOut)
def set_my_jadwal(
    data: JadwalIn,
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> JadwalOut:
    puskesmas_id, _ = _staff_puskesmas(db, user_id)
    cfg = cron_config_crud.get_by_puskesmas(db, puskesmas_id)
    if cfg is None:
        try:
            cfg = cron_config_crud.create(
                db,
                puskesmas_id=puskesmas_id,
                hour=data.jam,
                minute=data.menit,
                target_offset_days=0,  # model default; lookback_days: crud default (3)
                enabled=data.aktif,
                merge_mode=CronMergeMode.NORMAL,
                sync_mode=jadwal_sync_mode(data.isi_asik, None),
                create_new=data.daftarkan_pasien_baru,
            )
        except IntegrityError as e:  # a concurrent PUT created it first
            db.rollback()
            raise HTTPException(
                status.HTTP_409_CONFLICT, "Jadwal sedang diubah di tempat lain. Coba lagi."
            ) from e
    else:
        # Same path as the admin PATCH; merge_mode / lookback / offset untouched.
        cfg = apply_cron_config_update(db, cfg, CronConfigUpdate(
            hour=data.jam,
            minute=data.menit,
            enabled=data.aktif,
            sync_mode=jadwal_sync_mode(data.isi_asik, cfg.sync_mode),
            create_new=data.daftarkan_pasien_baru,
        ))
    logger.info(
        "me: jadwal saved for puskesmas %s by user %s: aktif=%s jam=%02d:%02d isi_asik=%s "
        "daftarkan_pasien_baru=%s → sync_mode=%s create_new=%s",
        puskesmas_id, user_id, data.aktif, data.jam, data.menit, data.isi_asik,
        data.daftarkan_pasien_baru, cfg.sync_mode, cfg.create_new,
    )
    return _jadwal_out(db, puskesmas_id, cfg)


# ─────────────────────────── default alamat ──────────────────────────────────

_SARAN_KEYS = ("provinsi", "kota", "kecamatan", "kelurahan")


def _saran(puskesmas_id: uuid.UUID, wilayah: dict) -> AsikAlamatSaran | None:
    try:
        levels = resolve_alamat(wilayah)
    except Exception as e:  # noqa: BLE001 - ASIK down / unexpected payload: no suggestion, still 200
        logger.warning("alamat-default: saran for %s unavailable: %s", puskesmas_id, e)
        return None
    return AsikAlamatSaran(**dict(zip(_SARAN_KEYS, levels, strict=False)))


def _alamat_out(db: Session, puskesmas_id: uuid.UUID) -> AlamatDefaultOut:
    row = db.execute(
        select(
            Puskesmas.asik_default_alamat,
            Puskesmas.simpus_wilayah,
            Puskesmas.asik_alamat_updated_by,
            Puskesmas.asik_alamat_updated_at,
        ).where(Puskesmas.id == puskesmas_id)
    ).one_or_none()
    if row is None:  # soft-deleted between the two reads
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Akun tidak terhubung ke puskesmas.")
    alamat, wilayah, updated_by, updated_at = row
    # Truthiness like the create batch (a JSON null / {} is "not set").
    alamat_out = AsikDefaultAlamat.model_validate(alamat) if alamat else None
    return AlamatDefaultOut(
        alamat=alamat_out,
        # Live resolver call (ASIK teritorial-service) only while unset.
        saran=_saran(puskesmas_id, wilayah) if alamat_out is None and wilayah else None,
        diubah_oleh=updated_by,
        diubah_pada=updated_at,
    )


@router.get("/puskesmas/alamat-default", response_model=AlamatDefaultOut)
def get_my_alamat_default(
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> AlamatDefaultOut:
    puskesmas_id, _ = _staff_puskesmas(db, user_id)
    return _alamat_out(db, puskesmas_id)


@router.put("/puskesmas/alamat-default", response_model=AlamatDefaultOut)
def set_my_alamat_default(
    data: AsikDefaultAlamat,
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> AlamatDefaultOut:
    puskesmas_id, label = _staff_puskesmas(db, user_id)
    if not crud.set_default_alamat(
        db, puskesmas_id, data.model_dump(), updated_by=f"{label} (petugas)"
    ):
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Akun tidak terhubung ke puskesmas.")
    logger.info("me: alamat default set for puskesmas %s by user %s", puskesmas_id, user_id)
    return _alamat_out(db, puskesmas_id)
