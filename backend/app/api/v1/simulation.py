from __future__ import annotations

import time
from typing import Dict, List

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.exceptions import LogicDetectiveError
from app.core.security import get_current_user
from app.db.session import get_db
from app.engine.simplifier import check_equivalence
from app.engine.simulator import (
    generate_truth_table,
    simulate_vectors,
    verify_against_specification,
)
from app.engine.validator import compile_circuit_or_raise
from app.models.user import User
from app.models.verification_run import VerificationRun
from app.schemas.simulation import (
    EquivalenceRequest,
    EquivalenceResponse,
    SimulateRequest,
    SimulateResponse,
    TruthTableResponse,
    VerifySpecRequest,
    VerifySpecResponse,
)
from app.services import circuit_service

router = APIRouter(prefix="/circuits", tags=["Simulation & Verification"])


@router.post(
    "/{circuit_id}/simulate",
    response_model=SimulateResponse,
    summary="Simulate circuit outputs for one or more binary input vectors",
)
def simulate_circuit(
    circuit_id: str,
    payload: SimulateRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SimulateResponse:
    circuit = circuit_service.get_owned_circuit(db, circuit_id, current_user.id)
    compiled = compile_circuit_or_raise(circuit.circuit_json)

    vectors: List[Dict[str, int]] = []
    if payload.vectors is not None:
        vectors = payload.vectors
    elif payload.inputs is not None:
        vectors = [payload.inputs]
    else:
        raise LogicDetectiveError("Provide either 'inputs' or 'vectors' in the request body.")

    t0 = time.perf_counter()
    results = simulate_vectors(compiled, vectors)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    run = VerificationRun(
        circuit_id=circuit.id,
        user_id=current_user.id,
        run_type="simulation",
        status="completed",
        passed=None,
        summary=f"Simulated {len(vectors)} input vector(s).",
        input_payload={"vector_count": len(vectors)},
        result_payload={"results": [r.model_dump() for r in results[:20]]},
        execution_time_ms=elapsed_ms,
    )
    db.add(run)
    db.commit()

    return SimulateResponse(
        circuit_id=circuit.id,
        results=results,
        execution_time_ms=elapsed_ms,
    )


@router.get(
    "/{circuit_id}/truth-table",
    response_model=TruthTableResponse,
    summary="Generate the complete exhaustive truth table for a circuit",
)
def get_truth_table(
    circuit_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TruthTableResponse:
    circuit = circuit_service.get_owned_circuit(db, circuit_id, current_user.id)
    compiled = compile_circuit_or_raise(circuit.circuit_json)

    t0 = time.perf_counter()
    rows = generate_truth_table(compiled)
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    run = VerificationRun(
        circuit_id=circuit.id,
        user_id=current_user.id,
        run_type="truth_table",
        status="completed",
        passed=None,
        summary=f"Generated {len(rows)}-row truth table.",
        input_payload={},
        result_payload={"total_rows": len(rows)},
        execution_time_ms=elapsed_ms,
    )
    db.add(run)
    db.commit()

    return TruthTableResponse(
        circuit_id=circuit.id,
        input_names=compiled.inputs,
        output_names=compiled.outputs,
        total_rows=len(rows),
        rows=rows,
        execution_time_ms=elapsed_ms,
    )


@router.post(
    "/{circuit_id}/verify",
    response_model=VerifySpecResponse,
    summary="Automatically verify circuit behavior against expressions, truth rows, or a golden circuit",
)
def verify_circuit_spec(
    circuit_id: str,
    payload: VerifySpecRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> VerifySpecResponse:
    circuit = circuit_service.get_owned_circuit(db, circuit_id, current_user.id)
    compiled = compile_circuit_or_raise(circuit.circuit_json)

    t0 = time.perf_counter()
    ref_json = (
        payload.reference_circuit.model_dump(mode="json")
        if payload.reference_circuit is not None
        else None
    )
    res = verify_against_specification(
        compiled,
        expected_expressions=payload.expected_expressions,
        expected_truth_table=payload.expected_truth_table,
        reference_circuit_json=ref_json,
    )
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    run = VerificationRun(
        circuit_id=circuit.id,
        user_id=current_user.id,
        run_type="automated_verification",
        status="completed",
        passed=res["passed"],
        summary=res["summary"],
        input_payload={"mode": res["mode"]},
        result_payload={
            "passed": res["passed"],
            "accuracy_pct": res["accuracy_pct"],
            "failed_cases": res["failed_cases"],
            "total_cases_checked": res["total_cases_checked"],
        },
        execution_time_ms=elapsed_ms,
    )
    db.add(run)
    db.commit()

    return VerifySpecResponse(
        circuit_id=circuit.id,
        passed=res["passed"],
        mode=res["mode"],
        total_cases_checked=res["total_cases_checked"],
        passed_cases=res["passed_cases"],
        failed_cases=res["failed_cases"],
        accuracy_pct=res["accuracy_pct"],
        mismatches=res["mismatches"],
        summary=res["summary"],
        execution_time_ms=elapsed_ms,
    )


@router.post(
    "/{circuit_id}/equivalence",
    response_model=EquivalenceResponse,
    summary="Formally check equivalence against another circuit or Boolean expressions using SymPy SAT",
)
def check_circuit_equivalence(
    circuit_id: str,
    payload: EquivalenceRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> EquivalenceResponse:
    circuit = circuit_service.get_owned_circuit(db, circuit_id, current_user.id)
    compiled_a = compile_circuit_or_raise(circuit.circuit_json)

    provided = sum(
        1
        for x in (
            payload.target_circuit_id,
            payload.target_circuit_json,
            payload.target_expressions,
        )
        if x is not None
    )
    if provided != 1:
        raise LogicDetectiveError(
            "Provide exactly one of 'target_circuit_id', 'target_circuit_json', or 'target_expressions'."
        )

    compiled_b = None
    if payload.target_circuit_id is not None:
        target_circuit = circuit_service.get_owned_circuit(
            db, payload.target_circuit_id, current_user.id
        )
        compiled_b = compile_circuit_or_raise(target_circuit.circuit_json)
    elif payload.target_circuit_json is not None:
        compiled_b = compile_circuit_or_raise(
            payload.target_circuit_json.model_dump(mode="json")
        )

    t0 = time.perf_counter()
    res = check_equivalence(
        compiled_a,
        compiled_b=compiled_b,
        target_expressions=payload.target_expressions,
    )
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    run = VerificationRun(
        circuit_id=circuit.id,
        user_id=current_user.id,
        run_type="equivalence_check",
        status="completed",
        passed=res["equivalent"],
        summary=res["summary"],
        input_payload={"target_circuit_id": payload.target_circuit_id},
        result_payload={
            "equivalent": res["equivalent"],
            "checked_outputs": [d.model_dump() for d in res["checked_outputs"]],
        },
        execution_time_ms=elapsed_ms,
    )
    db.add(run)
    db.commit()

    return EquivalenceResponse(
        equivalent=res["equivalent"],
        checked_outputs=res["checked_outputs"],
        summary=res["summary"],
        execution_time_ms=elapsed_ms,
    )
