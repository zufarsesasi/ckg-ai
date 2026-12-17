"""simpus_visits.content_hash: detect a corrected SIMPUS visit.

HMAC-SHA256 of the visit's ASIK conversion (simpus_to_asik), i.e. exactly what
would be sent to ASIK. A pull that sees a different hash for an existing visit
resets the paired MATCHED patient's merged_at / asik_synced_at, so the cron
re-merges and re-syncs it. NULL = not hashed yet (rows from before this
revision): never treated as a change, so the first pull after deploy does not
re-sync everything.

Revision ID: 0047_simpus_visit_content_hash
Revises: 0046_patient_implausible_fields
Create Date: 2026-12-17

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0047_simpus_visit_content_hash"
down_revision: str | None = "0046_patient_implausible_fields"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("simpus_visits", sa.Column("content_hash", sa.String(64), nullable=True))


def downgrade() -> None:
    op.drop_column("simpus_visits", "content_hash")
