"""SIMPUS wilayah + ASIK default-alamat audit.

- puskesmas.simpus_wilayah: the SIMPUS launch token's `wilayah` claim
  (provinsi / kabupaten / kecamatan / kelurahan, each {kode, nama} or null),
  refreshed on every SSO when it differs. Source of the ASIK default-alamat
  autofill / suggestion (app/services/asik_alamat_resolver.py).
- puskesmas.asik_alamat_updated_at / asik_alamat_updated_by: audit of the last
  asik_default_alamat change (internal admin, the puskesmas' petugas via
  /me/puskesmas/alamat-default, or "Otomatis dari SIMPUS"). Display label.

Revision ID: 0045_simpus_wilayah_alamat
Revises: 0044_asik_cred_staff
Create Date: 2026-12-15

"""
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0045_simpus_wilayah_alamat"
down_revision: str | None = "0044_asik_cred_staff"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "puskesmas",
        sa.Column("simpus_wilayah", postgresql.JSONB(), nullable=True),
    )
    op.add_column(
        "puskesmas", sa.Column("asik_alamat_updated_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "puskesmas", sa.Column("asik_alamat_updated_by", sa.String(255), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("puskesmas", "asik_alamat_updated_by")
    op.drop_column("puskesmas", "asik_alamat_updated_at")
    op.drop_column("puskesmas", "simpus_wilayah")
