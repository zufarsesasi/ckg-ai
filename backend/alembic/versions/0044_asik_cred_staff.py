"""Petugas-managed ASIK credential + ASIK login breaker.

- puskesmas.asik_cred_updated_at / asik_cred_updated_by: audit of the last
  set / clear of the ASIK credential (by an internal admin or, since this
  revision, by the puskesmas' own staff via /me/puskesmas/asik-credential).
  updated_by is a display label (name / username / email).
- puskesmas.asik_login_failures: consecutive ASIK jobs whose scraper printed
  ASIK_LOGIN_EXHAUSTED. A successful ASIK job resets it.
- puskesmas.asik_login_paused_at / asik_login_pause_reason: non-NULL = ASIK
  logins are paused for this puskesmas (protects the ASIK account from
  lockout). Cleared by a credential set / clear or the admin resume route.

Revision ID: 0044_asik_cred_staff
Revises: 0043_simpus_sso
Create Date: 2026-12-15

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0044_asik_cred_staff"
down_revision: str | None = "0043_simpus_sso"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "puskesmas", sa.Column("asik_cred_updated_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "puskesmas", sa.Column("asik_cred_updated_by", sa.String(255), nullable=True)
    )
    op.add_column(
        "puskesmas",
        sa.Column(
            "asik_login_failures", sa.Integer(), nullable=False, server_default="0"
        ),
    )
    op.add_column(
        "puskesmas", sa.Column("asik_login_paused_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "puskesmas", sa.Column("asik_login_pause_reason", sa.Text(), nullable=True)
    )


def downgrade() -> None:
    op.drop_column("puskesmas", "asik_login_pause_reason")
    op.drop_column("puskesmas", "asik_login_paused_at")
    op.drop_column("puskesmas", "asik_login_failures")
    op.drop_column("puskesmas", "asik_cred_updated_by")
    op.drop_column("puskesmas", "asik_cred_updated_at")
