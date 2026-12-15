"""Fill a puskesmas' ASIK default alamat from its SIMPUS wilayah.

Enqueued by POST /auth/simpus-sso when the puskesmas has no asik_default_alamat
yet but has a simpus_wilayah (the SSO request itself never talks to ASIK).
Idempotent: saves ONLY when all four levels resolve AND the alamat is still
unset at write time — never overwrites an admin / petugas value. A partial
match is left for the petugas to complete (GET /me/puskesmas/alamat-default
shows it as `saran`).
"""

import logging
import uuid
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.celery_app import celery_app
from app.crud import puskesmas as puskesmas_crud
from app.database import SessionLocal
from app.integrations.asik_teritorial import TeritorialUnavailable
from app.models.puskesmas import Puskesmas
from app.services.asik_alamat_resolver import resolve

logger = logging.getLogger(__name__)

AUTOFILL_LABEL = "Otomatis dari SIMPUS"
_ALAMAT_KEYS = ("provinsi", "kota", "kecamatan", "kelurahan")


@celery_app.task(
    name="asik_alamat.autofill",
    autoretry_for=(TeritorialUnavailable,),
    max_retries=2,
    default_retry_delay=60,
)
def autofill(puskesmas_id: str) -> dict[str, Any]:
    pid = uuid.UUID(puskesmas_id)
    db: Session = SessionLocal()
    try:
        row = db.execute(
            select(Puskesmas.simpus_wilayah, Puskesmas.asik_default_alamat)
            .where(Puskesmas.id == pid)
        ).one_or_none()
        if row is None or row.asik_default_alamat or not row.simpus_wilayah:
            return {"puskesmas_id": puskesmas_id, "result": "skipped"}
        # The read transaction is not held across the ASIK round-trips.
        db.rollback()
        levels = resolve(row.simpus_wilayah)
        if len(levels) < len(_ALAMAT_KEYS):
            logger.info(
                "asik_alamat.autofill %s: only %d/4 levels resolved — left for petugas",
                pid, len(levels),
            )
            return {"puskesmas_id": puskesmas_id, "result": "partial", "levels": len(levels)}
        alamat = {k: lv.model_dump() for k, lv in zip(_ALAMAT_KEYS, levels, strict=True)}
        written = puskesmas_crud.set_default_alamat(
            db, pid, alamat, updated_by=AUTOFILL_LABEL, only_if_unset=True
        )
        logger.info("asik_alamat.autofill %s: %s", pid, "saved" if written else "already set")
        return {"puskesmas_id": puskesmas_id, "result": "saved" if written else "already_set"}
    finally:
        db.close()
