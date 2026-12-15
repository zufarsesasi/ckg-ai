"""Puskesmas staff (typ "user") self-service: the only writes a petugas may do.

Petugas are read-only everywhere else (CLAUDE.md §7.15). Three deliberate
exceptions, all on their OWN puskesmas:
- set / replace / clear the ASIK credential, WRITE-ONLY — no route here ever
  returns the stored value (admins: /puskesmas/{id}/credentials/asik);
- the daily schedule (cron config) in plain fields — on/off, time, fill ASIK,
  register new patients (admins: /admin/puskesmas/{id}/cron-config, which also
  owns merge mode / lookback / offset / backfills / run-now / delete);
- the ASIK default alamat (the 4-level domicile the create-patient flow uses),
  pre-filled / suggested from the SIMPUS wilayah (admins: PATCH /puskesmas/{id}).
The puskesmas comes from the token's user row, never from the URL. Admin tokens
are refused (403).
"""

import logging
import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, load_only

from app.api.deps import get_current_user_id, get_db
from app.api.routes.cron_config import apply_cron_config_update
from app.crud import cron_config as cron_config_crud
from app.crud import puskesmas as crud
from app.models.cron_config import CronConfig, CronMergeMode, CronSyncMode
from app.models.puskesmas import Puskesmas
from app.models.user import User
from app.schemas.cron_config import CronConfigUpdate, JadwalIn, JadwalOut
from app.schemas.puskesmas import (
    AlamatDefaultOut,
    AsikAlamatSaran,
    AsikCredIn,
    AsikCredStatus,
    AsikDefaultAlamat,
    CredIn,
)
from app.services import asik_login_breaker as breaker
from app.services.asik_alamat_resolver import resolve as resolve_alamat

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


def _status(db: Session, puskesmas_id: uuid.UUID) -> AsikCredStatus:
    row = breaker.status_row(db, puskesmas_id)
    if row is None:  # soft-deleted between the two reads
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Akun tidak terhubung ke puskesmas.")
    return AsikCredStatus(**row)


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
    return _status(db, puskesmas_id)


@router.delete("/puskesmas/asik-credential", response_model=AsikCredStatus)
def clear_my_asik_credential(
    user_id: uuid.UUID = Depends(get_current_user_id),
    db: Session = Depends(get_db),
) -> AsikCredStatus:
    puskesmas_id, label = _staff_puskesmas(db, user_id)
    obj = _load_for_write(db, puskesmas_id)
    crud.clear_cred(db, obj, "asik", updated_by=label)
    return _status(db, puskesmas_id)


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
    return _alamat_out(db, puskesmas_id)
