from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any, Dict, List

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base

JSONType = JSONB().with_variant(JSON(), "sqlite")


class FaultSimulation(Base):
    """Persisted fault simulation and coverage analysis record."""

    __tablename__ = "fault_simulations"

    id: Mapped[str] = mapped_column(
        String(36), primary_key=True, default=lambda: str(uuid.uuid4())
    )
    circuit_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("circuits.id", ondelete="CASCADE"), nullable=False, index=True
    )
    user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    total_faults: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    detected_faults: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    undetected_faults: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    fault_coverage_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    test_vectors_used: Mapped[List[Dict[str, int]]] = mapped_column(
        JSONType, nullable=False, default=list
    )
    fault_details: Mapped[Dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )

    circuit = relationship("Circuit", back_populates="fault_simulations")
    user = relationship("User", back_populates="fault_simulations")
