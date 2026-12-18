"""patients.asik_default_fills: JSON 'null' → SQL NULL.

The column was plain JSONB, so a sync with no defaults stored the JSON value
``null`` instead of SQL NULL. The model now uses ``JSONB(none_as_null=True)``;
this rewrites the rows already written. Data only — no schema change.

Revision ID: 0048_default_fills_sql_null
Revises: 0047_simpus_visit_content_hash
Create Date: 2026-12-17

"""
from collections.abc import Sequence

from alembic import op

revision: str = "0048_default_fills_sql_null"
down_revision: str | None = "0047_simpus_visit_content_hash"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute(
        "UPDATE patients SET asik_default_fills = NULL "
        "WHERE asik_default_fills = 'null'::jsonb"
    )


def downgrade() -> None:
    # Nothing to restore: SQL NULL and JSON 'null' mean the same here.
    pass
