import uuid
from datetime import UTC, datetime
from typing import Literal

from sqlalchemy import func, or_
from sqlalchemy import update as sa_update
from sqlalchemy.orm import Session

from app.core.rate_limit import redis_client
from app.core.security import decrypt_cred, encrypt_cred
from app.models.puskesmas import Puskesmas
from app.schemas.puskesmas import CredIn, PuskesmasCreate, PuskesmasUpdate
from app.services import asik_cred_check as cred_check
from app.services import asik_login_breaker as breaker

CredKind = Literal["epus", "asik"]

# Explicit kind → column map. Never `epus if … else asik`: a third kind would
# silently write into the ASIK credential.
CRED_ATTR: dict[str, str] = {"epus": "epus_cred", "asik": "asik_cred"}


def alamat_unset():
    """asik_default_alamat is "not set": SQL NULL or a JSON null (an explicit
    Python None on a JSONB attribute is stored as JSON null)."""
    col = Puskesmas.asik_default_alamat
    return or_(col.is_(None), func.jsonb_typeof(col) == "null")


def _stamp_alamat_change(obj: Puskesmas, updated_by: str | None) -> None:
    obj.asik_alamat_updated_at = datetime.now(UTC)
    obj.asik_alamat_updated_by = updated_by[:255] if updated_by else None


def create(db: Session, data: PuskesmasCreate, *, updated_by: str | None = None) -> Puskesmas:
    obj = Puskesmas(
        name=data.name,
        epus_url=data.epus_url,
        simpus_puskesmas_id=data.simpus_puskesmas_id,
        asik_default_alamat=(
            data.asik_default_alamat.model_dump() if data.asik_default_alamat else None
        ),
    )
    if data.asik_default_alamat:
        _stamp_alamat_change(obj, updated_by)
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


def update(
    db: Session, obj: Puskesmas, data: PuskesmasUpdate, *, updated_by: str | None = None
) -> Puskesmas:
    """`obj` must have asik_default_alamat loaded: a changed alamat is audited."""
    for field, value in data.model_dump(exclude_unset=True).items():
        if field == "asik_default_alamat" and value != obj.asik_default_alamat:
            _stamp_alamat_change(obj, updated_by)
        setattr(obj, field, value)
    db.commit()
    db.refresh(obj)
    return obj


def set_default_alamat(
    db: Session, puskesmas_id: uuid.UUID, alamat: dict, *, updated_by: str, only_if_unset: bool = False
) -> bool:
    """One UPDATE of asik_default_alamat + its audit on a live puskesmas.
    only_if_unset: write only while the alamat is still unset (the autofill
    must never overwrite an admin / petugas value). Commits; True = written."""
    stmt = (
        sa_update(Puskesmas)
        .where(Puskesmas.id == puskesmas_id, Puskesmas.deleted_at.is_(None))
        .values(
            asik_default_alamat=alamat,
            asik_alamat_updated_at=datetime.now(UTC),
            asik_alamat_updated_by=updated_by[:255],
        )
    )
    if only_if_unset:
        stmt = stmt.where(alamat_unset())
    written = db.execute(stmt).rowcount == 1
    db.commit()
    return written


def soft_delete(db: Session, obj: Puskesmas) -> None:
    obj.deleted_at = datetime.now(UTC)
    db.commit()


def _stamp_asik_cred_change(obj: Puskesmas, updated_by: str | None) -> None:
    """Every ASIK credential set / clear (admin or staff): audit it and clear
    the login breaker — a new credential deserves a fresh login attempt."""
    obj.asik_cred_updated_at = datetime.now(UTC)
    obj.asik_cred_updated_by = updated_by[:255] if updated_by else None
    for col, value in breaker.reset_values().items():
        setattr(obj, col, value)


def _write_cred(
    db: Session, obj: Puskesmas, kind: CredKind, token: bytes | None, updated_by: str | None
) -> None:
    setattr(obj, CRED_ATTR[kind], token)
    if kind != "asik":
        db.commit()
        return
    puskesmas_id = obj.id
    _stamp_asik_cred_change(obj, updated_by)
    db.commit()
    # Drop the saved ASIK browser session so the next run logs in with the NEW
    # credential (a wrong new password must not hide behind the old session).
    breaker.invalidate_session(puskesmas_id)
    # The last "Cek kredensial" verdict described the old credential.
    cred_check.forget(redis_client(), puskesmas_id)


def set_cred(
    db: Session, obj: Puskesmas, kind: CredKind, data: CredIn, *, updated_by: str | None = None
) -> None:
    _write_cred(db, obj, kind, encrypt_cred(data.model_dump()), updated_by)


def clear_cred(
    db: Session, obj: Puskesmas, kind: CredKind, *, updated_by: str | None = None
) -> None:
    _write_cred(db, obj, kind, None, updated_by)


def get_cred_decrypted(obj: Puskesmas, kind: CredKind) -> dict[str, str] | None:
    token = getattr(obj, CRED_ATTR[kind])
    if token is None:
        return None
    return decrypt_cred(token)
