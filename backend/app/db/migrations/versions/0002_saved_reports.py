"""Add account-scoped saved_reports table for patient and batch report history.

Revision ID: 0002_saved_reports
Revises: 0001_initial
Create Date: 2026-12-09
"""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_saved_reports"
down_revision = "0001_initial"
branch_labels = None
depends_on = None

TS = sa.DateTime(timezone=True)


def upgrade() -> None:
    op.create_table(
        "saved_reports",
        sa.Column("id", sa.String(64), primary_key=True),
        sa.Column("username", sa.String(100), nullable=False),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column("saved", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("created_at", TS, nullable=False),
        sa.Column("updated_at", TS, nullable=False),
    )
    op.create_index("ix_saved_reports_username", "saved_reports", ["username"])
    op.create_index("ix_saved_reports_kind", "saved_reports", ["kind"])


def downgrade() -> None:
    op.drop_index("ix_saved_reports_kind", "saved_reports")
    op.drop_index("ix_saved_reports_username", "saved_reports")
    op.drop_table("saved_reports")
