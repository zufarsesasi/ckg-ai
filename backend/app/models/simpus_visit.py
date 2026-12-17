import uuid
from datetime import date

from sqlalchemy import Date, ForeignKey, Integer, LargeBinary, String, UniqueConstraint
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base
from app.models.base import TimestampMixin, UUIDPKMixin


class SimpusVisit(UUIDPKMixin, TimestampMixin, Base):
    """Raw mirror of one SIMPUS CKG visit (SIDAK-BE `ckgpull/kunjungan` item).

    Not a `patients` row on purpose — see migration 0041. Rows are replaced on
    every pull and deleted when SIMPUS stops returning them (CKG flag removed /
    visit no longer terlayani), so this is a mirror, not history.
    """

    __tablename__ = "simpus_visits"
    __table_args__ = (
        UniqueConstraint("puskesmas_id", "id_kunjungan", name="uq_simpus_visits_puskesmas_kunjungan"),
    )

    puskesmas_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("puskesmas.id"), nullable=False,
    )
    id_kunjungan: Mapped[int] = mapped_column(Integer, nullable=False)
    nik: Mapped[str] = mapped_column(String(32), nullable=False, server_default="")
    nama: Mapped[str] = mapped_column(String(255), nullable=False, server_default="")
    tanggal: Mapped[date] = mapped_column(Date, nullable=False)
    # Fernet-encrypted JSON of the SIMPUS item (identity + clinical data).
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)
    # HMAC of the visit's simpus_to_asik conversion (what reaches ASIK) — a new
    # value on a later pull = the visit was corrected (app/tasks/simpus.py).
    # NULL = not hashed yet / conversion failed: never counts as a change.
    content_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
