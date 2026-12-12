"""Add AI Voice Agent settings, conversations, messages, memories, and execution logs.

Revision ID: 0002_ai_voice_agent
Revises: 0001_initial_schema
Create Date: 2026-12-05 16:00:00.000000
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = "0002_ai_voice_agent"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def _json_type() -> sa.JSON:
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


def upgrade() -> None:
    op.create_table(
        "agent_settings",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("agent_name", sa.String(length=80), nullable=False, server_default="Nova"),
        sa.Column("voice_name", sa.String(length=160), nullable=False, server_default=""),
        sa.Column("voice_accent", sa.String(length=40), nullable=False, server_default="en-US"),
        sa.Column("speaking_speed", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column(
            "personality",
            sa.String(length=64),
            nullable=False,
            server_default="professional_helpful",
        ),
        sa.Column(
            "custom_personality_prompt", sa.Text(), nullable=False, server_default=""
        ),
        sa.Column("language", sa.String(length=32), nullable=False, server_default="en-US"),
        sa.Column(
            "wake_word_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")
        ),
        sa.Column(
            "auto_respond", sa.Boolean(), nullable=False, server_default=sa.text("true")
        ),
        sa.Column(
            "memory_enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")
        ),
        sa.Column(
            "is_available", sa.Boolean(), nullable=False, server_default=sa.text("true")
        ),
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
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_agent_settings_user_id", "agent_settings", ["user_id"], unique=True)

    op.create_table(
        "agent_conversations",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column(
            "title", sa.String(length=200), nullable=False, server_default="Assistant Session"
        ),
        sa.Column(
            "is_archived", sa.Boolean(), nullable=False, server_default=sa.text("false")
        ),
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
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_agent_conversations_user_id", "agent_conversations", ["user_id"], unique=False
    )

    op.create_table(
        "agent_messages",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("conversation_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("role", sa.String(length=32), nullable=False),
        sa.Column("content", sa.Text(), nullable=False, server_default=""),
        sa.Column("input_mode", sa.String(length=24), nullable=False, server_default="text"),
        sa.Column("tool_calls_json", _json_type(), nullable=False),
        sa.Column("ui_actions_json", _json_type(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.ForeignKeyConstraint(
            ["conversation_id"], ["agent_conversations.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_agent_messages_conversation_id",
        "agent_messages",
        ["conversation_id"],
        unique=False,
    )
    op.create_index(
        "ix_agent_messages_user_id", "agent_messages", ["user_id"], unique=False
    )

    op.create_table(
        "agent_memories",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("memory_key", sa.String(length=120), nullable=False),
        sa.Column("memory_value", sa.Text(), nullable=False),
        sa.Column(
            "category", sa.String(length=50), nullable=False, server_default="preference"
        ),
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
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_agent_memories_user_id", "agent_memories", ["user_id"], unique=False
    )
    op.create_index(
        "ix_agent_memories_memory_key", "agent_memories", ["memory_key"], unique=False
    )

    op.create_table(
        "agent_execution_logs",
        sa.Column("id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=36), nullable=False),
        sa.Column("conversation_id", sa.String(length=36), nullable=True),
        sa.Column("task_id", sa.String(length=36), nullable=False),
        sa.Column("user_command", sa.Text(), nullable=False, server_default=""),
        sa.Column("planned_steps_json", _json_type(), nullable=False),
        sa.Column("tool_name", sa.String(length=100), nullable=False, server_default=""),
        sa.Column("tool_args_json", _json_type(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False, server_default="completed"),
        sa.Column(
            "requires_confirmation",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("false"),
        ),
        sa.Column("confirmation_token", sa.String(length=80), nullable=True),
        sa.Column("result_summary", sa.Text(), nullable=False, server_default=""),
        sa.Column("error_message", sa.Text(), nullable=False, server_default=""),
        sa.Column("execution_time_ms", sa.Float(), nullable=False, server_default="0.0"),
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
        sa.ForeignKeyConstraint(
            ["conversation_id"], ["agent_conversations.id"], ondelete="SET NULL"
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("confirmation_token"),
    )
    op.create_index(
        "ix_agent_execution_logs_user_id",
        "agent_execution_logs",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        "ix_agent_execution_logs_conversation_id",
        "agent_execution_logs",
        ["conversation_id"],
        unique=False,
    )
    op.create_index(
        "ix_agent_execution_logs_task_id",
        "agent_execution_logs",
        ["task_id"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_agent_execution_logs_task_id", table_name="agent_execution_logs")
    op.drop_index(
        "ix_agent_execution_logs_conversation_id", table_name="agent_execution_logs"
    )
    op.drop_index("ix_agent_execution_logs_user_id", table_name="agent_execution_logs")
    op.drop_table("agent_execution_logs")

    op.drop_index("ix_agent_memories_memory_key", table_name="agent_memories")
    op.drop_index("ix_agent_memories_user_id", table_name="agent_memories")
    op.drop_table("agent_memories")

    op.drop_index("ix_agent_messages_user_id", table_name="agent_messages")
    op.drop_index("ix_agent_messages_conversation_id", table_name="agent_messages")
    op.drop_table("agent_messages")

    op.drop_index("ix_agent_conversations_user_id", table_name="agent_conversations")
    op.drop_table("agent_conversations")

    op.drop_index("ix_agent_settings_user_id", table_name="agent_settings")
    op.drop_table("agent_settings")
