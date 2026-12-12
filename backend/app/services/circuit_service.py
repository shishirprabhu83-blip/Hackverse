from __future__ import annotations

from typing import List, Optional, Tuple

from sqlalchemy.orm import Session

from app.core.exceptions import (
    CircuitValidationError,
    PermissionDeniedError,
    ResourceNotFoundError,
)
from app.engine.timing import analyze_timing
from app.engine.validator import CompiledCircuit, validate_circuit
from app.models.circuit import Circuit
from app.schemas.circuit import CircuitCreate, CircuitUpdate


def get_owned_circuit(db: Session, circuit_id: str, user_id: str) -> Circuit:
    """Fetch a circuit by ID and enforce owner access."""
    circuit = db.query(Circuit).filter(Circuit.id == circuit_id).first()
    if circuit is None:
        raise ResourceNotFoundError("Circuit", circuit_id)
    if circuit.owner_id != user_id:
        raise PermissionDeniedError("You do not have permission to access this circuit.")
    return circuit


def compile_circuit_model(circuit: Circuit) -> CompiledCircuit:
    """Compile and validate a stored Circuit ORM model."""
    result, compiled = validate_circuit(circuit.circuit_json)
    if not result.is_valid or compiled is None:
        raise CircuitValidationError(
            message="Stored circuit netlist is invalid.",
            details={"errors": result.errors, "warnings": result.warnings},
        )
    return compiled


def create_circuit(db: Session, owner_id: str, payload: CircuitCreate) -> Circuit:
    """Validate, analyze timing, and persist a new digital circuit."""
    circuit_dict = payload.circuit_json.model_dump(mode="json")
    val_result, compiled = validate_circuit(circuit_dict)
    if not val_result.is_valid or compiled is None:
        raise CircuitValidationError(
            message="Circuit netlist failed validation.",
            details={"errors": val_result.errors, "warnings": val_result.warnings},
        )

    timing = analyze_timing(compiled)
    circuit = Circuit(
        owner_id=owner_id,
        name=payload.name,
        description=payload.description,
        circuit_json=circuit_dict,
        input_names=compiled.inputs,
        output_names=compiled.outputs,
        gate_count=timing["gate_count"],
        logic_depth=timing["logic_depth"],
        estimated_delay_ns=timing["estimated_critical_path_delay_ns"],
        is_valid=True,
        validation_errors=[],
    )
    db.add(circuit)
    db.commit()
    db.refresh(circuit)
    return circuit


def list_circuits(
    db: Session,
    owner_id: str,
    skip: int = 0,
    limit: int = 50,
    search: Optional[str] = None,
) -> Tuple[int, List[Circuit]]:
    """List circuits owned by a user with optional name search."""
    query = db.query(Circuit).filter(Circuit.owner_id == owner_id)
    if search:
        query = query.filter(Circuit.name.ilike(f"%{search.strip()}%"))
    total = query.count()
    items = query.order_by(Circuit.updated_at.desc()).offset(skip).limit(limit).all()
    return total, items


def update_circuit(
    db: Session,
    circuit: Circuit,
    payload: CircuitUpdate,
) -> Circuit:
    """Update circuit metadata or netlist JSON, re-validating and re-computing metrics."""
    if payload.name is not None:
        circuit.name = payload.name
    if payload.description is not None:
        circuit.description = payload.description

    if payload.circuit_json is not None:
        circuit_dict = payload.circuit_json.model_dump(mode="json")
        val_result, compiled = validate_circuit(circuit_dict)
        if not val_result.is_valid or compiled is None:
            raise CircuitValidationError(
                message="Updated circuit netlist failed validation.",
                details={"errors": val_result.errors, "warnings": val_result.warnings},
            )
        timing = analyze_timing(compiled)
        circuit.circuit_json = circuit_dict
        circuit.input_names = compiled.inputs
        circuit.output_names = compiled.outputs
        circuit.gate_count = timing["gate_count"]
        circuit.logic_depth = timing["logic_depth"]
        circuit.estimated_delay_ns = timing["estimated_critical_path_delay_ns"]
        circuit.is_valid = True
        circuit.validation_errors = []

    db.add(circuit)
    db.commit()
    db.refresh(circuit)
    return circuit


def delete_circuit(db: Session, circuit: Circuit) -> None:
    """Delete a circuit and its cascaded verification/fault/report records."""
    db.delete(circuit)
    db.commit()
