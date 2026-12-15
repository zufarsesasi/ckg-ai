"""cron_step enum: add 'simpus' (SIMPUS pull replaces the ePuskesmas scrape step)

Postgres enum ADD VALUE cannot run inside a transaction block → autocommit.

Revision ID: 0042_cron_step_simpus
Revises: 0041_simpus_source
Create Date: 2026-12-14

"""
from collections.abc import Sequence

from alembic import op

revision: str = "0042_cron_step_simpus"
down_revision: str | None = "0041_simpus_source"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute("ALTER TYPE cron_step ADD VALUE IF NOT EXISTS 'simpus'")


def downgrade() -> None:
    # Postgres has no DROP VALUE for enums; leaving 'simpus' is harmless.
    pass
