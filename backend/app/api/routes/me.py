"""Puskesmas staff (typ "user") self-service: the ONE write a petugas may do.

Petugas are read-only everywhere else (CLAUDE.md §7.15). The deliberate
exception: they may set / replace / clear their own puskesmas' ASIK credential,
WRITE-ONLY — no route here ever returns the stored value. The puskesmas comes
from the token's user row, never from the URL. Admin tokens are refused (403):
admins manage credentials via /puskesmas/{id}/credentials/asik.
"""

import uuid

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, load_only

from app.api.deps import get_current_user_id, get_db
from app.crud import puskesmas as crud
from app.models.puskesmas import Puskesmas
from app.models.user import User
from app.schemas.puskesmas import AsikCredIn, AsikCredStatus, CredIn
from app.services import asik_login_breaker as breaker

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
