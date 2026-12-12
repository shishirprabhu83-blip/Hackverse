from __future__ import annotations

import time

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.engine.fault_simulator import run_fault_simulation
from app.engine.test_generator import generate_test_vectors, reduce_test_vectors
from app.engine.validator import compile_circuit_or_raise
from app.models.fault_simulation import FaultSimulation
from app.models.user import User
from app.models.verification_run import VerificationRun
from app.schemas.testing import (
    FaultModelType,
    FaultSimulationRequest,
    FaultSimulationResponse,
    TestGenStrategy,
    TestVectorGenRequest,
    TestVectorGenResponse,
    TestVectorReduceRequest,
)
from app.services import circuit_service

router = APIRouter(prefix="/circuits", tags=["ATPG & Fault Simulation"])


@router.post(
    "/{circuit_id}/test-vectors/generate",
    response_model=TestVectorGenResponse,
    summary="Generate and optionally compact test vectors using ATPG, exhaustive, or random strategies",
)
def generate_vectors(
    circuit_id: str,
    payload: TestVectorGenRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TestVectorGenResponse:
    circuit = circuit_service.get_owned_circuit(db, circuit_id, current_user.id)
    compiled = compile_circuit_or_raise(circuit.circuit_json)

    t0 = time.perf_counter()
    res = generate_test_vectors(
        compiled,
        strategy=payload.strategy,
        fault_models=payload.fault_models,
        max_vectors=payload.max_vectors,
        seed=payload.seed,
        reduce_vectors=payload.reduce_vectors,
    )
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    run = VerificationRun(
        circuit_id=circuit.id,
        user_id=current_user.id,
        run_type="test_vector_generation",
        status="completed",
        passed=True,
        summary=(
            f"Generated {res['reduced_count']} {res['strategy']} vector(s) "
            f"({res['fault_coverage_pct']}% target fault coverage)."
        ),
        input_payload=payload.model_dump(mode="json"),
        result_payload={
            "original_count": res["original_count"],
            "reduced_count": res["reduced_count"],
            "fault_coverage_pct": res["fault_coverage_pct"],
        },
        execution_time_ms=elapsed_ms,
    )
    db.add(run)
    db.commit()

    return TestVectorGenResponse(
        circuit_id=circuit.id,
        strategy=res["strategy"],
        original_count=res["original_count"],
        reduced_count=res["reduced_count"],
        reduction_pct=res["reduction_pct"],
        vectors=res["vectors"],
        fault_coverage_pct=res["fault_coverage_pct"],
        detected_faults=res["detected_faults"],
        total_faults=res["total_faults"],
        execution_time_ms=elapsed_ms,
    )


@router.post(
    "/{circuit_id}/test-vectors/reduce",
    response_model=TestVectorGenResponse,
    summary="Compact an existing set of test vectors while retaining achievable fault coverage",
)
def reduce_vectors(
    circuit_id: str,
    payload: TestVectorReduceRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TestVectorGenResponse:
    circuit = circuit_service.get_owned_circuit(db, circuit_id, current_user.id)
    compiled = compile_circuit_or_raise(circuit.circuit_json)

    t0 = time.perf_counter()
    reduced, detected, total_faults, coverage_pct = reduce_test_vectors(
        compiled, payload.vectors, fault_models=payload.fault_models
    )
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    orig_count = len(payload.vectors)
    red_count = len(reduced)
    reduction_pct = (
        round(((orig_count - red_count) / orig_count) * 100.0, 2)
        if orig_count > 0
        else 0.0
    )

    return TestVectorGenResponse(
        circuit_id=circuit.id,
        strategy="compaction",
        original_count=orig_count,
        reduced_count=red_count,
        reduction_pct=max(0.0, reduction_pct),
        vectors=reduced,
        fault_coverage_pct=coverage_pct,
        detected_faults=detected,
        total_faults=total_faults,
        execution_time_ms=elapsed_ms,
    )


@router.post(
    "/{circuit_id}/fault-simulation",
    response_model=FaultSimulationResponse,
    summary="Run stuck-at-0/1, gate mutation, and bridging fault simulation and coverage analysis",
)
def simulate_faults(
    circuit_id: str,
    payload: FaultSimulationRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FaultSimulationResponse:
    circuit = circuit_service.get_owned_circuit(db, circuit_id, current_user.id)
    compiled = compile_circuit_or_raise(circuit.circuit_json)

    t0 = time.perf_counter()
    vectors = payload.test_vectors
    if not vectors:
        atpg = generate_test_vectors(
            compiled,
            strategy=TestGenStrategy.ATPG,
            fault_models=[
                m
                for m in payload.fault_models
                if m in (FaultModelType.SA0, FaultModelType.SA1, FaultModelType.GATE_MUTATION)
            ]
            or [FaultModelType.SA0, FaultModelType.SA1],
            reduce_vectors=True,
        )
        vectors = atpg["vectors"]

    res = run_fault_simulation(
        compiled,
        vectors=vectors,
        fault_models=payload.fault_models,
        max_bridging_pairs=payload.max_bridging_pairs,
    )
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    fs_record = FaultSimulation(
        circuit_id=circuit.id,
        user_id=current_user.id,
        total_faults=res["total_faults"],
        detected_faults=res["detected_faults"],
        undetected_faults=res["undetected_faults"],
        fault_coverage_pct=res["fault_coverage_pct"],
        test_vectors_used=vectors,
        fault_details={
            "breakdown_by_type": [b.model_dump() for b in res["breakdown_by_type"]],
            "faults": [f.model_dump() for f in res["faults"]],
        },
    )
    db.add(fs_record)

    run = VerificationRun(
        circuit_id=circuit.id,
        user_id=current_user.id,
        run_type="fault_simulation",
        status="completed",
        passed=res["fault_coverage_pct"] >= 80.0,
        summary=(
            f"Fault coverage: {res['fault_coverage_pct']}% "
            f"({res['detected_faults']}/{res['total_faults']} faults detected)."
        ),
        input_payload={"vector_count": len(vectors)},
        result_payload={
            "fault_coverage_pct": res["fault_coverage_pct"],
            "detected_faults": res["detected_faults"],
            "total_faults": res["total_faults"],
        },
        execution_time_ms=elapsed_ms,
    )
    db.add(run)
    db.commit()
    db.refresh(fs_record)

    return FaultSimulationResponse(
        simulation_id=fs_record.id,
        circuit_id=circuit.id,
        total_faults=res["total_faults"],
        detected_faults=res["detected_faults"],
        undetected_faults=res["undetected_faults"],
        fault_coverage_pct=res["fault_coverage_pct"],
        test_vectors_count=len(vectors),
        test_vectors_used=vectors,
        breakdown_by_type=res["breakdown_by_type"],
        faults=res["faults"],
        execution_time_ms=elapsed_ms,
    )
