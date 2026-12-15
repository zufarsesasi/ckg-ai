import uuid
from typing import TYPE_CHECKING

from sqlalchemy import ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base
from app.models.base import SoftDeleteMixin, TimestampMixin, UUIDPKMixin

if TYPE_CHECKING:
    from app.models.puskesmas import Puskesmas


class User(UUIDPKMixin, TimestampMixin, SoftDeleteMixin, Base):
    __tablename__ = "users"

    # NULL for SIMPUS SSO users (staff sign in only via SIMPUS since 0043).
    email: Mapped[str | None] = mapped_column(String(320), unique=True, nullable=True, index=True)
    password_hash: Mapped[str | None] = mapped_column(nullable=True)
    # SIMPUS users.id_user (SSO launch-token `sub`) and username.
    simpus_user_id: Mapped[int | None] = mapped_column(
        Integer, unique=True, nullable=True
    )
    username: Mapped[str | None] = mapped_column(nullable=True)
    full_name: Mapped[str] = mapped_column(nullable=False)
    puskesmas_id: Mapped[uuid.UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("puskesmas.id"),
        nullable=False,
        index=True,
    )

    puskesmas: Mapped["Puskesmas"] = relationship(back_populates="users")
