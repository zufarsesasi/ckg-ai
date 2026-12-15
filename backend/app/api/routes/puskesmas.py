import uuid

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, load_only

from app.api.deps import (
    Principal,
    get_current_admin_id,
    get_dashboard_admin_id,
    get_dashboard_principal,
    get_db,
    get_internal_admin_principal,
)
from app.api.pagination import Page, PageParams, page_params, paginate
from app.core.rate_limit import enforce_decrypt_rate_limit
from app.crud import puskesmas as crud
from app.crud.puskesmas import CRED_ATTR, CredKind
from app.models.admin import Admin
from app.models.puskesmas import Puskesmas
from app.schemas.puskesmas import (
    AsikCredStatus,
    CredIn,
    CredOut,
    PuskesmasCreate,
    PuskesmasDetailOut,
    PuskesmasOut,
    PuskesmasUpdate,
)
from app.services import asik_login_breaker as breaker

router = APIRouter(prefix="/puskesmas", tags=["puskesmas"])

_PUSKESMAS_OUT_COLS = (
    Puskesmas.id, Puskesmas.name, Puskesmas.epus_url,
    Puskesmas.simpus_puskesmas_id, Puskesmas.asik_default_alamat, Puskesmas.created_at, Puskesmas.updated_at,
)
# puskesmas.simpus_puskesmas_id is UNIQUE (the only unique a create/update can hit).
_SIMPUS_ID_TAKEN = "ID SIMPUS ini sudah dipakai puskesmas lain"
# ASIK credential audit + login breaker (detail only, never the blob).
_ASIK_STATUS_COLS = (
    Puskesmas.asik_cred_updated_at, Puskesmas.asik_cred_updated_by,
    Puskesmas.asik_login_failures, Puskesmas.asik_login_paused_at,
    Puskesmas.asik_login_pause_reason,
)


def _detail_out(obj: Puskesmas, has_epus: bool, has_asik: bool) -> PuskesmasDetailOut:
    return PuskesmasDetailOut.model_validate(
        {**PuskesmasOut.model_validate(obj).model_dump(), "is_epus_cred_set": has_epus,
         "is_asik_cred_set": has_asik,
         **{c.key: getattr(obj, c.key) for c in _ASIK_STATUS_COLS}}
    )


def _authorize_cred_access(principal: Principal, puskesmas_id: uuid.UUID) -> None:
    if principal.typ == "user" and principal.puskesmas_id != puskesmas_id:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Forbidden")


def _admin_label(db: Session, principal: Principal, kind: CredKind) -> str | None:
    """ASIK credential audit label (admin email). Only ASIK is audited."""
    if kind != "asik":
        return None
    return db.scalar(select(Admin.email).where(Admin.id == principal.id))


def _alamat_label(db: Session, admin_id: uuid.UUID) -> str | None:
    """asik_default_alamat audit label for an admin change (admin email, like
    the ASIK credential audit)."""
    return db.scalar(select(Admin.email).where(Admin.id == admin_id))


@router.get("", response_model=Page[PuskesmasOut])
def list_puskesmas(
    params: PageParams = Depends(page_params),
    name: str | None = Query(default=None),
    db: Session = Depends(get_db),
    _: uuid.UUID = Depends(get_dashboard_admin_id),
) -> Page[PuskesmasOut]:
    stmt = select(Puskesmas).options(load_only(*_PUSKESMAS_OUT_COLS)).order_by(Puskesmas.created_at.desc())
    if name:
        stmt = stmt.where(Puskesmas.name.ilike(f"%{name}%"))
    items, total, pages = paginate(db, stmt, params)
    return Page[PuskesmasOut](
        items=[PuskesmasOut.model_validate(i) for i in items],
        total=total,
        page=params.page,
        size=params.size,
        pages=pages,
    )


@router.post("", response_model=PuskesmasOut, status_code=status.HTTP_201_CREATED)
def create_puskesmas(
    data: PuskesmasCreate,
    db: Session = Depends(get_db),
    admin_id: uuid.UUID = Depends(get_current_admin_id),
) -> PuskesmasOut:
    label = _alamat_label(db, admin_id) if data.asik_default_alamat else None
    try:
        obj = crud.create(db, data, updated_by=label)
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, _SIMPUS_ID_TAKEN) from e
    return PuskesmasOut.model_validate(obj)


@router.get("/{id}", response_model=PuskesmasDetailOut)
def get_puskesmas(
    id: uuid.UUID,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_dashboard_principal),
) -> PuskesmasDetailOut:
    # A puskesmas user may read only their own puskesmas; a foreign one is
    # indistinguishable from a nonexistent one.
    if principal.typ == "user" and principal.puskesmas_id != id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Puskesmas not found")
    row = db.execute(
        select(
            Puskesmas,
            Puskesmas.epus_cred.isnot(None),
            Puskesmas.asik_cred.isnot(None),
        )
        .options(load_only(*_PUSKESMAS_OUT_COLS, *_ASIK_STATUS_COLS))
        .where(Puskesmas.id == id)
    ).one_or_none()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Puskesmas not found")
    obj, has_epus, has_asik = row
    return _detail_out(obj, has_epus, has_asik)


@router.patch("/{id}", response_model=PuskesmasDetailOut)
def update_puskesmas(
    id: uuid.UUID,
    data: PuskesmasUpdate,
    db: Session = Depends(get_db),
    admin_id: uuid.UUID = Depends(get_current_admin_id),
) -> PuskesmasDetailOut:
    obj = db.scalar(
        select(Puskesmas)
        .options(load_only(*_PUSKESMAS_OUT_COLS, *_ASIK_STATUS_COLS))
        .where(Puskesmas.id == id)
    )
    if obj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Puskesmas not found")
    # crud.update audits only an actual alamat change; the label is looked up
    # only when the alamat is in the payload at all.
    label = _alamat_label(db, admin_id) if "asik_default_alamat" in data.model_fields_set else None
    try:
        updated = crud.update(db, obj, data, updated_by=label)
    except IntegrityError as e:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, _SIMPUS_ID_TAKEN) from e
    has_epus, has_asik = db.execute(
        select(
            Puskesmas.epus_cred.isnot(None),
            Puskesmas.asik_cred.isnot(None),
        ).where(Puskesmas.id == id)
    ).one()
    return _detail_out(updated, has_epus, has_asik)


@router.delete("/{id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_puskesmas(
    id: uuid.UUID,
    db: Session = Depends(get_db),
    _: uuid.UUID = Depends(get_current_admin_id),
) -> None:
    obj = db.scalar(
        select(Puskesmas).options(load_only(Puskesmas.id)).where(Puskesmas.id == id)
    )
    if obj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Puskesmas not found")
    crud.soft_delete(db, obj)


@router.put("/{id}/credentials/{kind}", status_code=status.HTTP_204_NO_CONTENT)
def set_puskesmas_cred(
    id: uuid.UUID,
    kind: CredKind,
    data: CredIn,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_internal_admin_principal),
) -> None:
    _authorize_cred_access(principal, id)
    cred_col = getattr(Puskesmas, CRED_ATTR[kind])
    obj = db.scalar(
        select(Puskesmas).options(load_only(Puskesmas.id, cred_col)).where(Puskesmas.id == id)
    )
    if obj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Puskesmas not found")
    crud.set_cred(db, obj, kind, data, updated_by=_admin_label(db, principal, kind))


@router.delete("/{id}/credentials/{kind}", status_code=status.HTTP_204_NO_CONTENT)
def clear_puskesmas_cred(
    id: uuid.UUID,
    kind: CredKind,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_internal_admin_principal),
) -> None:
    _authorize_cred_access(principal, id)
    cred_col = getattr(Puskesmas, CRED_ATTR[kind])
    obj = db.scalar(
        select(Puskesmas).options(load_only(Puskesmas.id, cred_col)).where(Puskesmas.id == id)
    )
    if obj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Puskesmas not found")
    crud.clear_cred(db, obj, kind, updated_by=_admin_label(db, principal, kind))


@router.post("/{id}/credentials/{kind}/decrypt", response_model=CredOut)
def get_puskesmas_cred_decrypted(
    id: uuid.UUID,
    kind: CredKind,
    db: Session = Depends(get_db),
    principal: Principal = Depends(get_internal_admin_principal),
) -> CredOut:
    _authorize_cred_access(principal, id)
    enforce_decrypt_rate_limit(principal.id, id)
    cred_col = getattr(Puskesmas, CRED_ATTR[kind])
    obj = db.scalar(
        select(Puskesmas).options(load_only(Puskesmas.id, cred_col)).where(Puskesmas.id == id)
    )
    if obj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Puskesmas not found")
    plain = crud.get_cred_decrypted(obj, kind)
    if plain is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Credential not set")
    return CredOut(**plain)


@router.post("/{id}/asik-login/resume", response_model=AsikCredStatus)
def resume_asik_login(
    id: uuid.UUID,
    db: Session = Depends(get_db),
    _: Principal = Depends(get_internal_admin_principal),
) -> AsikCredStatus:
    """Clear the ASIK login pause + failure counter without re-entering the
    credential (e.g. after a CAPTCHA-solver outage caused the failures)."""
    if not breaker.resume(db, id):
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Puskesmas not found")
    row = breaker.status_row(db, id)
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Puskesmas not found")
    return AsikCredStatus(**row)
