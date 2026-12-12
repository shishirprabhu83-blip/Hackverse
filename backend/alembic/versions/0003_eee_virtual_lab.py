"""Add Electrical & Electronics Virtual Lab projects and circuits tables.

Revision ID: 0003_eee_virtual_lab
Revises: 0002_ai_voice_agent
Create Date: 2026-12-05 16:30:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0003_eee_virtual_lab"
down_revision: Union[str, None] = "0002_ai_voice_agent"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _json_type() -> sa.JSON:
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "eee_projects",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("owner_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_eee_projects_owner_id", "eee_projects", ["owner_id"])

    op.create_table(
        "eee_circuits",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("owner_id", sa.String(length=36), nullable=False),
        sa.Column("project_id", sa.String(length=36), nullable=True),
        sa.Column("folder_name", sa.String(length=120), nullable=False, server_default="General Lab"),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("domain_mode", sa.String(length=32), nullable=False, server_default="mixed"),
        sa.Column("component_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("wire_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_shared", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("share_token", sa.String(length=64), nullable=False),
        sa.Column("circuit_json", _json_type(), nullable=False),
        sa.Column("last_summary_json", _json_type(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["project_id"], ["eee_projects.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("share_token"),
    )
    op.create_index("ix_eee_circuits_owner_id", "eee_circuits", ["owner_id"])
    op.create_index("ix_eee_circuits_project_id", "eee_circuits", ["project_id"])
    op.create_index("ix_eee_circuits_name", "eee_circuits", ["name"])
    op.create_index("ix_eee_circuits_share_token", "eee_circuits", ["share_token"], unique=True)


def downgrade() -> None:
    op.drop_index("ix_eee_circuits_share_token", table_name="eee_circuits")
    op.drop_index("ix_eee_circuits_name", table_name="eee_circuits")
    op.drop_index("ix_eee_circuits_project_id", table_name="eee_circuits")
    op.drop_index("ix_eee_circuits_owner_id", table_name="eee_circuits")
    op.drop_table("eee_circuits")
    op.drop_index("ix_eee_projects_owner_id", table_name="eee_projects")
    op.drop_table("eee_projects")
