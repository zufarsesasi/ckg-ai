"""patients.asik_create_block: don't retry a CREATE that ASIK answered for good.

A register attempt that ASIK answers "already_served" (CKG already received
this year) or "dukcapil_invalid" (identity rejected) gives the same answer
every day until the SIMPUS visit is corrected. The column marks such a row so
the CREATE step skips it; a pull that sees the visit's content_hash change
clears it (app/tasks/simpus.py).

Backfill: the outcome of each patient's latest sync job, when that outcome is
one of the two (already_served was already terminal via the sync_jobs
error_message; dukcapil_invalid was retried every run).

Revision ID: 0049_patient_create_block
Revises: 0048_default_fills_sql_null
Create Date: 2026-12-22

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0049_patient_create_block"
down_revision: str | None = "0048_default_fills_sql_null"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("patients", sa.Column("asik_create_block", sa.String(32), nullable=True))
    op.execute(
        """
        UPDATE patients p SET asik_create_block = j.code
        FROM (
            SELECT DISTINCT ON (patient_id)
                   patient_id, split_part(error_message, ':', 1) AS code
            FROM sync_jobs
            WHERE deleted_at IS NULL
            ORDER BY patient_id, created_at DESC
        ) j
        WHERE p.id = j.patient_id
          AND j.code IN ('already_served', 'dukcapil_invalid')
          AND p.asik_synced_at IS NULL
          AND p.deleted_at IS NULL
        """
    )


def downgrade() -> None:
    op.drop_column("patients", "asik_create_block")
