from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.engine.validator import validate_circuit
from app.models.user import User
from app.schemas.circuit import (
    CircuitCreate,
    CircuitDefinition,
    CircuitListResponse,
    CircuitResponse,
    CircuitUpdate,
    CircuitValidationResult,
)
from app.services import circuit_service

router = APIRouter(prefix="/circuits", tags=["Circuits"])


@router.post(
    "/validate",
    response_model=CircuitValidationResult,
    summary="Validate a JSON circuit netlist without saving",
)
def validate_circuit_payload(
    payload: CircuitDefinition,
    _current_user: User = Depends(get_current_user),
) -> CircuitValidationResult:
    result, _ = validate_circuit(payload)
    return result


@router.post(
    "",
    response_model=CircuitResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create and validate a new digital circuit",
)
def create_circuit(
    payload: CircuitCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CircuitResponse:
    circuit = circuit_service.create_circuit(db, current_user.id, payload)
    return CircuitResponse.model_validate(circuit)


@router.get(
    "",
    response_model=CircuitListResponse,
    summary="List circuits belonging to the authenticated user",
)
def list_circuits(
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    search: Optional[str] = Query(default=None, max_length=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CircuitListResponse:
    total, items = circuit_service.list_circuits(
        db, owner_id=current_user.id, skip=skip, limit=limit, search=search
    )
    return CircuitListResponse(
        total=total,
        items=[CircuitResponse.model_validate(item) for item in items],
    )


@router.get(
    "/{circuit_id}",
    response_model=CircuitResponse,
    summary="Retrieve a specific circuit by ID",
)
def get_circuit(
    circuit_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CircuitResponse:
    circuit = circuit_service.get_owned_circuit(db, circuit_id, current_user.id)
    return CircuitResponse.model_validate(circuit)


@router.put(
    "/{circuit_id}",
    response_model=CircuitResponse,
    summary="Update a circuit's metadata or netlist JSON",
)
@router.patch(
    "/{circuit_id}",
    response_model=CircuitResponse,
    summary="Partially update a circuit's metadata or netlist JSON",
)
def update_circuit(
    circuit_id: str,
    payload: CircuitUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CircuitResponse:
    circuit = circuit_service.get_owned_circuit(db, circuit_id, current_user.id)
    updated = circuit_service.update_circuit(db, circuit, payload)
    return CircuitResponse.model_validate(updated)


@router.delete(
    "/{circuit_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a circuit and its associated verification records",
)
def delete_circuit(
    circuit_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> Response:
    circuit = circuit_service.get_owned_circuit(db, circuit_id, current_user.id)
    circuit_service.delete_circuit(db, circuit)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
