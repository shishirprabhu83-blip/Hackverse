from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

JSONType = JSONB().with_variant(JSON(), "sqlite")


class Circuit(Base):
    """Stored digital logic circuit netlist and derived metrics."""

    __tablename__ = "circuits"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    owner_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    circuit_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, nullable=False)
    input_names: Mapped[List[str]] = mapped_column(JSONType, nullable=False, default=list)
    output_names: Mapped[List[str]] = mapped_column(JSONType, nullable=False, default=list)
    gate_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    logic_depth: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    estimated_delay_ns: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    is_valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    validation_errors: Mapped[List[str]] = mapped_column(JSONType, nullable=False, default=list)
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

    owner = relationship("User", back_populates="circuits")
    verification_runs = relationship(
        "VerificationRun", back_populates="circuit", cascade="all, delete-orphan"
    )
    fault_simulations = relationship(
        "FaultSimulation", back_populates="circuit", cascade="all, delete-orphan"
    )
    reports = relationship("ReportRecord", back_populates="circuit", cascade="all, delete-orphan")
