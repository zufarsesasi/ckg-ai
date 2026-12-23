"""patients.asik_create_block_detail: where/when ASIK already served the patient.

The CREATE step now asks ASIK's register-pre before filling the registration
form; for "already_served" it answers with the health centre, screening date
and service. Stored so the patient list can tell the petugas where and when.
No backfill: older blocks came from the full register flow, which has no
structured detail.

Revision ID: 0050_patient_create_block_detail
Revises: 0049_patient_create_block
Create Date: 2026-12-23

"""
from collections.abc import Sequence

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision: str = "0050_patient_create_block_detail"
down_revision: str | None = "0049_patient_create_block"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "patients",
        sa.Column("asik_create_block_detail", postgresql.JSONB(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("patients", "asik_create_block_detail")
