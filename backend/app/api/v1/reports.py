from __future__ import annotations

from io import BytesIO

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.models.report import ReportRecord
from app.models.user import User
from app.schemas.report import (
    PDFReportRequest,
    ReportListResponse,
    ReportMetadataResponse,
)
from app.services import circuit_service, report_service

router = APIRouter(tags=["PDF Reports"])


@router.post(
    "/circuits/{circuit_id}/report/pdf",
    summary="Generate and download a comprehensive PDF verification report via ReportLab",
    responses={
        200: {
            "content": {"application/pdf": {}},
            "description": "Generated PDF verification report",
        }
    },
)
def generate_pdf_report(
    circuit_id: str,
    payload: PDFReportRequest = PDFReportRequest(),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> StreamingResponse:
    circuit = circuit_service.get_owned_circuit(db, circuit_id, current_user.id)
    pdf_bytes, record = report_service.generate_circuit_pdf_report(
        db=db,
        circuit=circuit,
        user_id=current_user.id,
        request=payload,
    )

    headers = {
        "Content-Disposition": f'attachment; filename="{record.file_name}"',
        "X-Report-Id": record.id,
    }
    return StreamingResponse(
        BytesIO(pdf_bytes),
        media_type="application/pdf",
        headers=headers,
    )


@router.get(
    "/reports",
    response_model=ReportListResponse,
    summary="List all generated PDF report metadata records for the current user",
)
def list_user_reports(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ReportListResponse:
    query = db.query(ReportRecord).filter(ReportRecord.user_id == current_user.id)
    total = query.count()
    items = (
        query.order_by(ReportRecord.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )
    return ReportListResponse(
        total=total,
        items=[ReportMetadataResponse.model_validate(item) for item in items],
    )


@router.get(
    "/circuits/{circuit_id}/reports",
    response_model=ReportListResponse,
    summary="List PDF report metadata records for a specific circuit",
)
def list_circuit_reports(
    circuit_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> ReportListResponse:
    circuit = circuit_service.get_owned_circuit(db, circuit_id, current_user.id)
    items = (
        db.query(ReportRecord)
        .filter(ReportRecord.circuit_id == circuit.id)
        .order_by(ReportRecord.created_at.desc())
        .all()
    )
    return ReportListResponse(
        total=len(items),
        items=[ReportMetadataResponse.model_validate(item) for item in items],
    )
