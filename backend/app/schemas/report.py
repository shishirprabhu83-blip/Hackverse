from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List

from pydantic import BaseModel, Field


class PDFReportRequest(BaseModel):
    title: str = Field(
        default="Automated Digital Circuit Verification Report",
        min_length=1,
        max_length=255,
    )
    include_truth_table: bool = Field(default=True)
    include_fault_analysis: bool = Field(default=True)
    include_simplification: bool = Field(default=True)
    include_timing_analysis: bool = Field(default=True)
    max_truth_table_rows: int = Field(default=64, ge=1, le=512)


class ReportMetadataResponse(BaseModel):
    id: str
    circuit_id: str
    title: str
    report_type: str
    file_name: str
    byte_size: int
    metadata_json: Dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}


class ReportListResponse(BaseModel):
    total: int
    items: List[ReportMetadataResponse]
