"""patients.implausible_fields: merge numeric-bounds flags.

[{field, lo, hi}] per patient whose source value broke a bound in
app/services/plausibility.py, written with merged_data (NULL = none). Labels
and bounds only, never values, so the dashboard notification can filter in SQL
without decrypting merged_data. Partial index: the notification only ever
reads the flagged rows.

Revision ID: 0046_patient_implausible_fields
Revises: 0045_simpus_wilayah_alamat
Create Date: 2026-12-17

"""
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0046_patient_implausible_fields"
down_revision: str | None = "0045_simpus_wilayah_alamat"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "patients",
        sa.Column("implausible_fields", postgresql.JSONB(), nullable=True),
    )
    op.create_index(
        "ix_patients_implausible",
        "patients",
        ["puskesmas_id"],
        postgresql_where=sa.text("implausible_fields IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_index("ix_patients_implausible", table_name="patients")
    op.drop_column("patients", "implausible_fields")
