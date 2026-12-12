"""Initial PostgreSQL schema for The Logic Detective.

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-04 00:00:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _json_type() -> sa.JSON:
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("username", sa.String(length=100), nullable=False),
        sa.Column("full_name", sa.String(length=255), nullable=False, server_default=""),
        sa.Column("hashed_password", sa.String(length=255), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.create_index("ix_users_username", "users", ["username"], unique=True)

    op.create_table(
        "circuits",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("owner_id", sa.String(length=36), nullable=False),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("circuit_json", _json_type(), nullable=False),
        sa.Column("input_names", _json_type(), nullable=False),
        sa.Column("output_names", _json_type(), nullable=False),
        sa.Column("gate_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("logic_depth", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("estimated_delay_ns", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("is_valid", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("validation_errors", _json_type(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.ForeignKeyConstraint(["owner_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_circuits_owner_id", "circuits", ["owner_id"], unique=False)
    op.create_index("ix_circuits_name", "circuits", ["name"], unique=False)

    op.create_table(
        "verification_runs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("circuit_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("run_type", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="completed"),
        sa.Column("passed", sa.Boolean(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("input_payload", _json_type(), nullable=False),
        sa.Column("result_payload", _json_type(), nullable=False),
        sa.Column("execution_time_ms", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.ForeignKeyConstraint(["circuit_id"], ["circuits.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_verification_runs_circuit_id", "verification_runs", ["circuit_id"])
    op.create_index("ix_verification_runs_user_id", "verification_runs", ["user_id"])
    op.create_index("ix_verification_runs_run_type", "verification_runs", ["run_type"])

    op.create_table(
        "fault_simulations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("circuit_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("total_faults", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("detected_faults", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("undetected_faults", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("fault_coverage_pct", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("test_vectors_used", _json_type(), nullable=False),
        sa.Column("fault_details", _json_type(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.ForeignKeyConstraint(["circuit_id"], ["circuits.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_fault_simulations_circuit_id", "fault_simulations", ["circuit_id"])
    op.create_index("ix_fault_simulations_user_id", "fault_simulations", ["user_id"])

    op.create_table(
        "reports",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("circuit_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("report_type", sa.String(length=64), nullable=False, server_default="full_verification"),
        sa.Column("file_name", sa.String(length=255), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("metadata_json", _json_type(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.ForeignKeyConstraint(["circuit_id"], ["circuits.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_reports_circuit_id", "reports", ["circuit_id"])
    op.create_index("ix_reports_user_id", "reports", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_reports_user_id", table_name="reports")
    op.drop_index("ix_reports_circuit_id", table_name="reports")
    op.drop_table("reports")

    op.drop_index("ix_fault_simulations_user_id", table_name="fault_simulations")
    op.drop_index("ix_fault_simulations_circuit_id", table_name="fault_simulations")
    op.drop_table("fault_simulations")

    op.drop_index("ix_verification_runs_run_type", table_name="verification_runs")
    op.drop_index("ix_verification_runs_user_id", table_name="verification_runs")
    op.drop_index("ix_verification_runs_circuit_id", table_name="verification_runs")
    op.drop_table("verification_runs")

    op.drop_index("ix_circuits_name", table_name="circuits")
    op.drop_index("ix_circuits_owner_id", table_name="circuits")
    op.drop_table("circuits")

    op.drop_index("ix_users_username", table_name="users")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
