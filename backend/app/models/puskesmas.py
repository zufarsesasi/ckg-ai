from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import DateTime, Integer, LargeBinary, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin, UUIDPKMixin

if TYPE_CHECKING:
    from app.models.user import User


class Puskesmas(UUIDPKMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "puskesmas"

    name: Mapped[str] = mapped_column(nullable=False)
    epus_url: Mapped[str | None] = mapped_column(nullable=True)
    # Unused since 2026-12-15: ASIK has one national host (settings.ASIK_HOST).
    asik_url: Mapped[str | None] = mapped_column(nullable=True)
    epus_cred: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    asik_cred: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    # Unused since 2026-12-15 (kept, not dropped): the SIMPUS pull uses ONE
    # service credential from settings (SIMPUS_API_URL / SIMPUS_PULL_USERNAME /
    # SIMPUS_PULL_TOKEN). Never read or written.
    simpus_api_url: Mapped[str | None] = mapped_column(nullable=True)
    simpus_cred: Mapped[bytes | None] = mapped_column(LargeBinary, nullable=True)
    # SIMPUS id_puskesmas: the puskesmas is SIMPUS-enabled iff set. The pull
    # sends it as id_puskesmas; the SSO launch token's puskesmas_id looks it up.
    # Set by an internal admin or by SSO auto-provisioning.
    simpus_puskesmas_id: Mapped[int | None] = mapped_column(
        Integer, unique=True, nullable=True
    )

    # Audit of the last ASIK credential set / clear (internal admin, or the
    # puskesmas' own staff via /me/puskesmas/asik-credential). Display label.
    asik_cred_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    asik_cred_updated_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # ASIK login breaker (app/services/asik_login_breaker.py): consecutive ASIK
    # jobs whose login loop was exhausted; at the threshold logins are paused
    # (paused_at non-NULL) until the credential is set / cleared or an admin
    # resumes. Never load asik_cred just to read these.
    asik_login_failures: Mapped[int] = mapped_column(
        Integer, nullable=False, server_default="0", default=0
    )
    asik_login_paused_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    asik_login_pause_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Default domicile for the ASIK "create new patient" flow: ePus has only a
    # free-text address and the ASIK registration step-2 "Alamat Domisili" is a
    # 4-level Provinsi/Kota/Kecamatan/Kelurahan cascade, so we store the
    # puskesmas' own location (picked from ASIK's teritorial-service list, so the
    # names match the cascade exactly) as the fallback. Shape:
    # {"provinsi": {"name","code"}, "kota": {...}, "kecamatan": {...}, "kelurahan": {...}}.
    asik_default_alamat: Mapped[dict | None] = mapped_column(JSONB, nullable=True)
    # Audit of the last asik_default_alamat change (internal admin, petugas via
    # /me/puskesmas/alamat-default, or the SIMPUS autofill). Display label.
    asik_alamat_updated_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    asik_alamat_updated_by: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # SIMPUS wilayah from the SSO launch token (provinsi / kabupaten / kecamatan
    # / kelurahan, each {"kode", "nama"} or null), refreshed on every SSO when it
    # differs. Feeds app/services/asik_alamat_resolver.py.
    simpus_wilayah: Mapped[dict | None] = mapped_column(JSONB, nullable=True)

    # Loop-agent bookkeeping. Stamped ONLY when a run reaches a real verdict
    # (covered / no_data) — never on bad_login/failed, so those retry on the
    # nightly sweep until a human fixes the cause. There is deliberately no
    # cooldown: the nightly selection picks rows where this IS NULL.
    last_checked_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    users: Mapped[list["User"]] = relationship(back_populates="puskesmas")
