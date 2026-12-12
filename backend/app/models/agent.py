from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

JSONType = JSONB().with_variant(JSON(), "sqlite")


class AgentSettings(Base):
    """Per-user customizable AI Voice Agent identity, voice, and behavioral preferences."""

    __tablename__ = "agent_settings"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    user_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        index=True,
        nullable=False,
    )
    agent_name: Mapped[str] = mapped_column(String(80), nullable=False, default="Nova")
    voice_name: Mapped[str] = mapped_column(String(160), nullable=False, default="")
    voice_accent: Mapped[str] = mapped_column(String(40), nullable=False, default="en-US")
    speaking_speed: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    personality: Mapped[str] = mapped_column(
        String(64), nullable=False, default="professional_helpful"
    )
    custom_personality_prompt: Mapped[str] = mapped_column(
        Text, nullable=False, default=""
    )
    language: Mapped[str] = mapped_column(String(32), nullable=False, default="en-US")
    wake_word_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    auto_respond: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    memory_enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_available: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    user = relationship("User", back_populates="agent_settings")


class AgentConversation(Base):
    """Persistent conversation session between a user and their personalized AI agent."""

    __tablename__ = "agent_conversations"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(
        String(200), nullable=False, default="Assistant Session"
    )
    is_archived: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    user = relationship("User", back_populates="agent_conversations")
    messages = relationship(
        "AgentMessage",
        back_populates="conversation",
        cascade="all, delete-orphan",
        order_by="AgentMessage.created_at.asc()",
    )


class AgentMessage(Base):
    """Individual user or assistant turn persisted for context retention & history."""

    __tablename__ = "agent_messages"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    conversation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("agent_conversations.id", ondelete="CASCADE"),
        index=True,
        nullable=False,
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    role: Mapped[str] = mapped_column(String(32), nullable=False)
    content: Mapped[str] = mapped_column(Text, nullable=False, default="")
    input_mode: Mapped[str] = mapped_column(String(24), nullable=False, default="text")
    tool_calls_json: Mapped[List[Dict[str, Any]]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    ui_actions_json: Mapped[List[Dict[str, Any]]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    conversation = relationship("AgentConversation", back_populates="messages")


class AgentMemory(Base):
    """Persisted user preferences, domain conventions, and facts remembered by the agent."""

    __tablename__ = "agent_memories"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    memory_key: Mapped[str] = mapped_column(String(120), index=True, nullable=False)
    memory_value: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(
        String(50), nullable=False, default="preference"
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    user = relationship("User", back_populates="agent_memories")


class AgentExecutionLog(Base):
    """Audit and confirmation log for autonomous agent actions and tool calls."""

    __tablename__ = "agent_execution_logs"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    conversation_id: Mapped[Optional[str]] = mapped_column(
        String(36),
        ForeignKey("agent_conversations.id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    task_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    user_command: Mapped[str] = mapped_column(Text, nullable=False, default="")
    planned_steps_json: Mapped[List[Dict[str, Any]]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    tool_name: Mapped[str] = mapped_column(String(100), nullable=False, default="")
    tool_args_json: Mapped[Dict[str, Any]] = mapped_column(
        JSONType, nullable=False, default=dict
    )
    status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="completed"
    )
    requires_confirmation: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False
    )
    confirmation_token: Mapped[Optional[str]] = mapped_column(
        String(80), unique=True, nullable=True
    )
    result_summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    error_message: Mapped[str] = mapped_column(Text, nullable=False, default="")
    execution_time_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    user = relationship("User", back_populates="agent_execution_logs")
