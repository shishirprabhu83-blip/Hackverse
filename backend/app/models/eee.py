from __future__ import annotations

import secrets
import uuid
from datetime import datetime, timezone
from typing import Any, Dict, Optional

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.dialects import postgresql
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.types import JSON

from app.db.base import Base

JSONType = JSON().with_variant(postgresql.JSONB(astext_type=Text()), "postgresql")


class EEEProject(Base):
    """Folder / project workspace grouping EEE laboratory schematics."""

    __tablename__ = "eee_projects"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    owner_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    owner = relationship("User", back_populates="eee_projects")
    circuits = relationship("EEECircuit", back_populates="project", cascade="all, delete-orphan")


class EEECircuit(Base):
    """Saved multi-domain Electrical & Electronics Engineering Lab schematic."""

    __tablename__ = "eee_circuits"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    owner_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    project_id: Mapped[Optional[str]] = mapped_column(
        String(36), ForeignKey("eee_projects.id", ondelete="SET NULL"), nullable=True, index=True
    )
    folder_name: Mapped[str] = mapped_column(String(120), nullable=False, default="General Lab")
    name: Mapped[str] = mapped_column(String(160), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    domain_mode: Mapped[str] = mapped_column(String(32), nullable=False, default="mixed")
    component_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    wire_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_shared: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    share_token: Mapped[str] = mapped_column(
        String(64), nullable=False, unique=True, index=True, default=lambda: secrets.token_urlsafe(18)
    )
    circuit_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, nullable=False)
    last_summary_json: Mapped[Dict[str, Any]] = mapped_column(JSONType, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    owner = relationship("User", back_populates="eee_circuits")
    project = relationship("EEEProject", back_populates="circuits")
