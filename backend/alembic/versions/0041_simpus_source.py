"""SIMPUS (SIDAK) as a data source: per-puskesmas API URL + credential, and a
raw mirror of SIMPUS CKG visits pulled from SIDAK-BE `ckgpull/kunjungan`.

- puskesmas.simpus_api_url: full SIDAK-BE API base URL (prod uses a path prefix,
  e.g. https://host/simpus-api), so it is NOT a bare-domain BaseUrl.
- puskesmas.simpus_cred: Fernet {email: username, password: token}, same shape
  as epus_cred/asik_cred so the existing credentials routes serve it.
- simpus_visits: one row per SIMPUS visit (is_ckg=1, terlayani), raw payload
  Fernet-encrypted. Kept OUT of `patients` until a simpus_to_asik converter
  exists: every merge/report path decodes patients.scraped_epus_data as EPUS
  shape, and match_status has no SIMPUS meaning yet.

Revision ID: 0041_simpus_source
Revises: 0040_loop_changes_ready
Create Date: 2026-12-14

"""
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0041_simpus_source"
down_revision: str | None = "0040_loop_changes_ready"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("puskesmas", sa.Column("simpus_api_url", sa.String(), nullable=True))
    op.add_column("puskesmas", sa.Column("simpus_cred", sa.LargeBinary(), nullable=True))
    op.create_table(
        "simpus_visits",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "puskesmas_id", postgresql.UUID(as_uuid=True),
            sa.ForeignKey("puskesmas.id"), nullable=False,
        ),
        sa.Column("id_kunjungan", sa.Integer(), nullable=False),
        sa.Column("nik", sa.String(32), nullable=False, server_default=""),
        sa.Column("nama", sa.String(255), nullable=False, server_default=""),
        sa.Column("tanggal", sa.Date(), nullable=False),
        sa.Column("data", sa.LargeBinary(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("puskesmas_id", "id_kunjungan", name="uq_simpus_visits_puskesmas_kunjungan"),
    )
    op.create_index("ix_simpus_visits_puskesmas_tanggal", "simpus_visits", ["puskesmas_id", "tanggal"])


def downgrade() -> None:
    op.drop_index("ix_simpus_visits_puskesmas_tanggal", table_name="simpus_visits")
    op.drop_table("simpus_visits")
    op.drop_column("puskesmas", "simpus_cred")
    op.drop_column("puskesmas", "simpus_api_url")
