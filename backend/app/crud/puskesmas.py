from datetime import UTC, datetime
from typing import Literal

from sqlalchemy.orm import Session

from app.core.security import decrypt_cred, encrypt_cred
from app.models.puskesmas import Puskesmas
from app.schemas.puskesmas import CredIn, PuskesmasCreate, PuskesmasUpdate
from app.services import asik_login_breaker as breaker

CredKind = Literal["epus", "asik", "simpus"]

# Explicit kind → column map. Never `epus if … else asik`: a third kind would
# silently write into the ASIK credential.
CRED_ATTR: dict[str, str] = {"epus": "epus_cred", "asik": "asik_cred", "simpus": "simpus_cred"}


def create(db: Session, data: PuskesmasCreate) -> Puskesmas:
    obj = Puskesmas(
        name=data.name,
        epus_url=data.epus_url,
        asik_url=data.asik_url,
        asik_default_alamat=(
            data.asik_default_alamat.model_dump() if data.asik_default_alamat else None
        ),
    )
    db.add(obj)
    db.commit()
    db.refresh(obj)
    return obj


def update(db: Session, obj: Puskesmas, data: PuskesmasUpdate) -> Puskesmas:
    for field, value in data.model_dump(exclude_unset=True).items():
        setattr(obj, field, value)
    db.commit()
    db.refresh(obj)
    return obj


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
