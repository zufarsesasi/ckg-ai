"""SIMPUS -> CKG Bot single sign-on.

Puskesmas staff now sign in only via SIMPUS (POST /auth/simpus-sso); the local
staff password login is disabled.

- users.simpus_user_id: SIMPUS users.id_user (launch-token `sub`), unique. The
  SSO endpoint finds the row by this, including soft-deleted rows (a
  soft-deleted row = access revoked by an admin).
- users.username: SIMPUS username (display / admin list).
- users.email / users.password_hash: now nullable (SSO users have neither).
- puskesmas.simpus_puskesmas_id: SIMPUS id_puskesmas, unique. Set by the SIMPUS
  pull from the ckgpull response; the launch token's puskesmas_id must match it.

Downgrade: the SET NOT NULL on users.email / users.password_hash fails once SSO
users (NULL email / password_hash) exist; remove or fix those rows first.

Revision ID: 0043_simpus_sso
Revises: 0042_cron_step_simpus
Create Date: 2026-12-15

"""
from collections.abc import Sequence

import sqlalchemy as sa

from alembic import op

revision: str = "0043_simpus_sso"
down_revision: str | None = "0042_cron_step_simpus"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("users", sa.Column("simpus_user_id", sa.Integer(), nullable=True))
    op.add_column("users", sa.Column("username", sa.String(), nullable=True))
    op.create_unique_constraint("uq_users_simpus_user_id", "users", ["simpus_user_id"])
    op.alter_column("users", "email", existing_type=sa.String(320), nullable=True)
    op.alter_column("users", "password_hash", existing_type=sa.String(), nullable=True)
    op.add_column("puskesmas", sa.Column("simpus_puskesmas_id", sa.Integer(), nullable=True))
    op.create_unique_constraint(
        "uq_puskesmas_simpus_puskesmas_id", "puskesmas", ["simpus_puskesmas_id"]
    )


def downgrade() -> None:
    op.drop_constraint("uq_puskesmas_simpus_puskesmas_id", "puskesmas", type_="unique")
    op.drop_column("puskesmas", "simpus_puskesmas_id")
    op.alter_column("users", "password_hash", existing_type=sa.String(), nullable=False)
    op.alter_column("users", "email", existing_type=sa.String(320), nullable=False)
    op.drop_constraint("uq_users_simpus_user_id", "users", type_="unique")
    op.drop_column("users", "username")
    op.drop_column("users", "simpus_user_id")
