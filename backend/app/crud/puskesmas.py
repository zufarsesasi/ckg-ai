from datetime import UTC, datetime
from typing import Literal

from sqlalchemy.orm import Session

from app.core.security import decrypt_cred, encrypt_cred
from app.models.puskesmas import Puskesmas
from app.schemas.puskesmas import CredIn, PuskesmasCreate, PuskesmasUpdate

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


def set_cred(db: Session, obj: Puskesmas, kind: CredKind, data: CredIn) -> None:
    setattr(obj, CRED_ATTR[kind], encrypt_cred(data.model_dump()))
    db.commit()


def clear_cred(db: Session, obj: Puskesmas, kind: CredKind) -> None:
    setattr(obj, CRED_ATTR[kind], None)
    db.commit()


def get_cred_decrypted(obj: Puskesmas, kind: CredKind) -> dict[str, str] | None:
    token = getattr(obj, CRED_ATTR[kind])
    if token is None:
        return None
    return decrypt_cred(token)
