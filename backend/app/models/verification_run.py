from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy import JSON, Boolean, DateTime, Float, ForeignKey, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

JSONType = JSONB().with_variant(JSON(), "sqlite")


class VerificationRun(Base):
    """Audit log of simulation, truth-table, verification, equivalence, or simplification runs."""

    __tablename__ = "verification_runs"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    circuit_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("circuits.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    run_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="completed")
    passed: Mapped[Optional[bool]] = mapped_column(Boolean, nullable=True)
    summary: Mapped[str] = mapped_column(Text, nullable=False, default="")
    input_payload: Mapped[Dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    result_payload: Mapped[Dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    execution_time_ms: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    circuit = relationship("Circuit", back_populates="verification_runs")
    user = relationship("User", back_populates="verification_runs")
