from __future__ import annotations

from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, Query, Response, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.exceptions import ResourceNotFoundError
from app.core.security import get_current_user
from app.db.session import get_db
from app.eee.catalog import get_catalog_dict
from app.eee.curriculum import EEE_CURRICULUM_EXPERIMENTS
from app.eee.reporting import generate_eee_pdf_bytes
from app.eee.runner import run_eee_simulation
from app.eee.validator import parse_spice_netlist, validate_and_compile_eee_circuit
from app.models.eee import EEECircuit, EEEProject
from app.models.user import User
from app.schemas.eee import (
    EEECircuitCreate,
    EEECircuitDefinition,
    EEECircuitResponse,
    EEECircuitUpdate,
    EEEProjectCreate,
    EEEProjectResponse,
    EEEReportRequest,
    EEESimulationResponse,
    EEEValidationResponse,
)

router = APIRouter(prefix="/eee", tags=["EEE Virtual Laboratory"])


class SpiceImportRequest(BaseModel):
    spice_netlist: str


@router.get("/catalog", summary="Get full categorized EEE Lab component catalog (Categories A-H)")
def eee_catalog() -> Dict[str, Any]:
    return get_catalog_dict()


@router.get("/curriculum", summary="Get guided EEE lab experiments across 11 engineering subjects")
def eee_curriculum(
    subject: Optional[str] = Query(default=None),
    difficulty: Optional[str] = Query(default=None),
) -> Dict[str, Any]:
    items = EEE_CURRICULUM_EXPERIMENTS
    if subject:
        items = [e for e in items if e["subject"].lower() == subject.strip().lower()]
    if difficulty:
        items = [e for e in items if e["difficulty"].lower() == difficulty.strip().lower()]
    subjects = sorted({e["subject"] for e in EEE_CURRICULUM_EXPERIMENTS})
    return {"total": len(items), "subjects": subjects, "items": items}


@router.post("/validate", response_model=EEEValidationResponse, summary="Validate electrical schematic topology, pins, ground, and short circuits")
def validate_eee(
    payload: EEECircuitDefinition,
    _current_user: User = Depends(get_current_user),
) -> EEEValidationResponse:
    return validate_and_compile_eee_circuit(payload).validation


@router.post("/simulate", response_model=EEESimulationResponse, summary="Run DC, AC, Transient, Power Electronics, Machine & Sequential EEE simulation")
def simulate_eee(
    payload: EEECircuitDefinition,
    _current_user: User = Depends(get_current_user),
) -> EEESimulationResponse:
    return run_eee_simulation(payload)


@router.post("/spice/import", response_model=EEECircuitDefinition, summary="Parse a SPICE .cir netlist deck into an interactive EEE Lab schematic")
def import_spice(
    payload: SpiceImportRequest,
    _current_user: User = Depends(get_current_user),
) -> EEECircuitDefinition:
    return parse_spice_netlist(payload.spice_netlist)


@router.post("/report/pdf", summary="Generate and download a ReportLab EEE laboratory PDF report")
def download_eee_pdf(
    payload: EEEReportRequest,
    _current_user: User = Depends(get_current_user),
) -> Response:
    sim_res = run_eee_simulation(payload.circuit_json)
    pdf_bytes = generate_eee_pdf_bytes(
        title=payload.title,
        circuit_name=payload.circuit_name,
        circuit=payload.circuit_json,
        sim=sim_res,
    )
    safe_name = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in payload.circuit_name)[:48]
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="eee_report_{safe_name}.pdf"'},
    )


# ------------------------------------------------------------------
# Projects & Saved EEE Circuits CRUD / Sharing
# ------------------------------------------------------------------


@router.get("/projects", response_model=List[EEEProjectResponse], summary="List user's EEE laboratory projects")
def list_eee_projects(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> List[EEEProjectResponse]:
    rows = (
        db.query(EEEProject)
        .filter(EEEProject.owner_id == current_user.id)
        .order_by(EEEProject.updated_at.desc())
        .all()
    )
    return [EEEProjectResponse.model_validate(r) for r in rows]


@router.post("/projects", response_model=EEEProjectResponse, status_code=status.HTTP_201_CREATED, summary="Create an EEE laboratory project folder")
def create_eee_project(
    payload: EEEProjectCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> EEEProjectResponse:
    proj = EEEProject(owner_id=current_user.id, name=payload.name.strip(), description=payload.description.strip())
    db.add(proj)
    db.commit()
    db.refresh(proj)
    return EEEProjectResponse.model_validate(proj)


@router.delete("/projects/{project_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete an EEE project")
def delete_eee_project(
    project_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    proj = (
        db.query(EEEProject)
        .filter(EEEProject.id == project_id, EEEProject.owner_id == current_user.id)
        .first()
    )
    if proj is None:
        raise ResourceNotFoundError("EEEProject", project_id)
    db.delete(proj)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/circuits", summary="List user's saved EEE Lab circuits")
def list_eee_circuits(
    folder_name: Optional[str] = Query(default=None),
    search: Optional[str] = Query(default=None),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Dict[str, Any]:
    q = db.query(EEECircuit).filter(EEECircuit.owner_id == current_user.id)
    if folder_name:
        q = q.filter(EEECircuit.folder_name == folder_name)
    if search and search.strip():
        q = q.filter(EEECircuit.name.ilike(f"%{search.strip()}%"))
    items = q.order_by(EEECircuit.updated_at.desc()).limit(100).all()
    return {
        "total": len(items),
        "items": [EEECircuitResponse.model_validate(c).model_dump() for c in items],
    }


@router.post("/circuits", response_model=EEECircuitResponse, status_code=status.HTTP_201_CREATED, summary="Save a new EEE circuit schematic")
def create_eee_circuit(
    payload: EEECircuitCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> EEECircuitResponse:
    sim_summary: Dict[str, Any] = {}
    val = validate_and_compile_eee_circuit(payload.circuit_json).validation
    sim_summary["is_valid"] = val.is_valid
    sim_summary["node_count"] = val.node_count

    row = EEECircuit(
        owner_id=current_user.id,
        project_id=payload.project_id,
        folder_name=payload.folder_name.strip() or "General Lab",
        name=payload.name.strip(),
        description=payload.description.strip(),
        domain_mode=payload.circuit_json.domain_mode,
        component_count=len(payload.circuit_json.components),
        wire_count=len(payload.circuit_json.wires),
        circuit_json=payload.circuit_json.model_dump(),
        last_summary_json=sim_summary,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return EEECircuitResponse.model_validate(row)


@router.get("/circuits/{circuit_id}", response_model=EEECircuitResponse, summary="Get saved EEE circuit by ID")
def get_eee_circuit(
    circuit_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> EEECircuitResponse:
    row = (
        db.query(EEECircuit)
        .filter(EEECircuit.id == circuit_id, EEECircuit.owner_id == current_user.id)
        .first()
    )
    if row is None:
        raise ResourceNotFoundError("EEECircuit", circuit_id)
    return EEECircuitResponse.model_validate(row)


@router.put("/circuits/{circuit_id}", response_model=EEECircuitResponse, summary="Update saved EEE circuit schematic")
def update_eee_circuit(
    circuit_id: str,
    payload: EEECircuitUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> EEECircuitResponse:
    row = (
        db.query(EEECircuit)
        .filter(EEECircuit.id == circuit_id, EEECircuit.owner_id == current_user.id)
        .first()
    )
    if row is None:
        raise ResourceNotFoundError("EEECircuit", circuit_id)
    if payload.name is not None:
        row.name = payload.name.strip()
    if payload.description is not None:
        row.description = payload.description.strip()
    if payload.folder_name is not None:
        row.folder_name = payload.folder_name.strip() or "General Lab"
    if payload.project_id is not None:
        row.project_id = payload.project_id
    if payload.is_shared is not None:
        row.is_shared = payload.is_shared
    if payload.circuit_json is not None:
        row.domain_mode = payload.circuit_json.domain_mode
        row.component_count = len(payload.circuit_json.components)
        row.wire_count = len(payload.circuit_json.wires)
        row.circuit_json = payload.circuit_json.model_dump()
        val = validate_and_compile_eee_circuit(payload.circuit_json).validation
        row.last_summary_json = {"is_valid": val.is_valid, "node_count": val.node_count}

    db.add(row)
    db.commit()
    db.refresh(row)
    return EEECircuitResponse.model_validate(row)


@router.delete("/circuits/{circuit_id}", status_code=status.HTTP_204_NO_CONTENT, summary="Delete saved EEE circuit")
def delete_eee_circuit(
    circuit_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    row = (
        db.query(EEECircuit)
        .filter(EEECircuit.id == circuit_id, EEECircuit.owner_id == current_user.id)
        .first()
    )
    if row is None:
        raise ResourceNotFoundError("EEECircuit", circuit_id)
    db.delete(row)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/shared/{share_token}", response_model=EEECircuitResponse, summary="Load a publicly shared EEE schematic read-only")
def get_shared_eee_circuit(
    share_token: str,
    db: Session = Depends(get_db),
) -> EEECircuitResponse:
    row = (
        db.query(EEECircuit)
        .filter(EEECircuit.share_token == share_token, EEECircuit.is_shared.is_(True))
        .first()
    )
    if row is None:
        raise ResourceNotFoundError("SharedEEECircuit", share_token)
    return EEECircuitResponse.model_validate(row)
