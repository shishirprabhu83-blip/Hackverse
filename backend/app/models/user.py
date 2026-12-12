from __future__ import annotations

import uuid
from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class User(Base):
    """Registered user account."""

    __tablename__ = "users"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    username: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    full_name: Mapped[str] = mapped_column(String(255), nullable=False, default="")
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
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

    circuits = relationship("Circuit", back_populates="owner", cascade="all, delete-orphan")
    verification_runs = relationship(
        "VerificationRun", back_populates="user", cascade="all, delete-orphan"
    )
    fault_simulations = relationship(
        "FaultSimulation", back_populates="user", cascade="all, delete-orphan"
    )
    reports = relationship("ReportRecord", back_populates="user", cascade="all, delete-orphan")
    agent_settings = relationship(
        "AgentSettings",
        back_populates="user",
        uselist=False,
        cascade="all, delete-orphan",
    )
    agent_conversations = relationship(
        "AgentConversation", back_populates="user", cascade="all, delete-orphan"
    )
    agent_memories = relationship(
        "AgentMemory", back_populates="user", cascade="all, delete-orphan"
    )
    agent_execution_logs = relationship(
        "AgentExecutionLog", back_populates="user", cascade="all, delete-orphan"
    )
    eee_projects = relationship(
        "EEEProject", back_populates="owner", cascade="all, delete-orphan"
    )
    eee_circuits = relationship(
        "EEECircuit", back_populates="owner", cascade="all, delete-orphan"
    )
