from __future__ import annotations

import time
from typing import Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core.security import get_current_user
from app.db.session import get_db
from app.engine.simplifier import simplify_circuit
from app.engine.timing import analyze_timing
from app.engine.validator import compile_circuit_or_raise
from app.models.circuit import Circuit
from app.models.fault_simulation import FaultSimulation
from app.models.user import User
from app.models.verification_run import VerificationRun
from app.schemas.analysis import (
    AnalyticsOverviewResponse,
    CircuitAnalyticsResponse,
    FaultSimulationHistoryItem,
    FaultSimulationListResponse,
    SimplifyRequest,
    SimplifyResponse,
    TimingAnalysisResponse,
    VerificationRunHistoryItem,
    VerificationRunListResponse,
)
from app.services import analytics_service, circuit_service

router = APIRouter(tags=["Simplification, Timing & Analytics"])


@router.post(
    "/circuits/{circuit_id}/simplify",
    response_model=SimplifyResponse,
    summary="Simplify circuit Boolean expressions using SymPy and synthesize an optimized netlist",
)
def simplify_circuit_endpoint(
    circuit_id: str,
    payload: SimplifyRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> SimplifyResponse:
    circuit = circuit_service.get_owned_circuit(db, circuit_id, current_user.id)
    compiled = compile_circuit_or_raise(circuit.circuit_json)

    t0 = time.perf_counter()
    res = simplify_circuit(
        compiled,
        form=payload.form,
        synthesize_netlist=payload.synthesize_netlist,
    )
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)

    run = VerificationRun(
        circuit_id=circuit.id,
        user_id=current_user.id,
        run_type="boolean_simplification",
        status="completed",
        passed=True,
        summary=(
            f"Simplified {len(res['outputs'])} output(s) with "
            f"{res['overall_reduction_pct']}% literal reduction."
        ),
        input_payload=payload.model_dump(),
        result_payload={
            "total_original_literals": res["total_original_literals"],
            "total_simplified_literals": res["total_simplified_literals"],
            "overall_reduction_pct": res["overall_reduction_pct"],
        },
        execution_time_ms=elapsed_ms,
    )
    db.add(run)
    db.commit()

    return SimplifyResponse(
        circuit_id=circuit.id,
        outputs=res["outputs"],
        total_original_literals=res["total_original_literals"],
        total_simplified_literals=res["total_simplified_literals"],
        overall_reduction_pct=res["overall_reduction_pct"],
        simplified_circuit_json=res["simplified_circuit_json"],
        simplified_gate_count=res["simplified_gate_count"],
        execution_time_ms=elapsed_ms,
    )


@router.get(
    "/circuits/{circuit_id}/timing",
    response_model=TimingAnalysisResponse,
    summary="Analyze logic depth, fanout distribution, and estimated critical-path delay",
)
def timing_analysis_endpoint(
    circuit_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> TimingAnalysisResponse:
    circuit = circuit_service.get_owned_circuit(db, circuit_id, current_user.id)
    compiled = compile_circuit_or_raise(circuit.circuit_json)
    timing = analyze_timing(compiled)

    return TimingAnalysisResponse(
        circuit_id=circuit.id,
        gate_count=timing["gate_count"],
        logic_depth=timing["logic_depth"],
        estimated_critical_path_delay_ns=timing["estimated_critical_path_delay_ns"],
        critical_path=timing["critical_path"],
        gate_type_distribution=timing["gate_type_distribution"],
        level_width_distribution=timing["level_width_distribution"],
        max_fanout=timing["max_fanout"],
        average_fanout=timing["average_fanout"],
        node_timings=timing["node_timings"],
    )


@router.get(
    "/analytics/overview",
    response_model=AnalyticsOverviewResponse,
    summary="Get overall verification, fault coverage, and complexity analytics for the current user",
)
def analytics_overview(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> AnalyticsOverviewResponse:
    return analytics_service.get_analytics_overview(db, current_user.id)


@router.get(
    "/analytics/circuits/{circuit_id}",
    response_model=CircuitAnalyticsResponse,
    summary="Get detailed analytics for a specific circuit",
)
def circuit_analytics(
    circuit_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> CircuitAnalyticsResponse:
    return analytics_service.get_circuit_analytics(db, circuit_id, current_user.id)


@router.get(
    "/runs",
    response_model=VerificationRunListResponse,
    summary="List verification, simulation, equivalence, and simplification history",
)
def list_verification_runs(
    circuit_id: Optional[str] = Query(default=None),
    run_type: Optional[str] = Query(default=None),
    skip: int = Query(default=0, ge=0),
    limit: int = Query(default=50, ge=1, le=200),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> VerificationRunListResponse:
    query = db.query(VerificationRun).filter(VerificationRun.user_id == current_user.id)
    if circuit_id:
        circuit_service.get_owned_circuit(db, circuit_id, current_user.id)
        query = query.filter(VerificationRun.circuit_id == circuit_id)
    if run_type:
        query = query.filter(VerificationRun.run_type == run_type)

    total = query.count()
    runs = (
        query.order_by(VerificationRun.created_at.desc())
        .offset(skip)
        .limit(limit)
        .all()
    )

    circuit_ids = {r.circuit_id for r in runs}
    name_map = {}
    if circuit_ids:
        circuits = db.query(Circuit).filter(Circuit.id.in_(circuit_ids)).all()
        name_map = {c.id: c.name for c in circuits}

    items = [
        VerificationRunHistoryItem(
            id=r.id,
            circuit_id=r.circuit_id,
            circuit_name=name_map.get(r.circuit_id, "Unknown Circuit"),
            run_type=r.run_type,
            status=r.status,
            passed=r.passed,
            summary=r.summary,
            input_payload=r.input_payload,
            result_payload=r.result_payload,
            execution_time_ms=r.execution_time_ms,
            created_at=r.created_at.isoformat(),
        )
        for r in runs
    ]
    return VerificationRunListResponse(total=total, items=items)


@router.get(
    "/circuits/{circuit_id}/fault-simulations",
    response_model=FaultSimulationListResponse,
    summary="List historical fault simulation runs for a circuit",
)
def list_circuit_fault_simulations(
    circuit_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FaultSimulationListResponse:
    circuit = circuit_service.get_owned_circuit(db, circuit_id, current_user.id)
    sims = (
        db.query(FaultSimulation)
        .filter(FaultSimulation.circuit_id == circuit.id)
        .order_by(FaultSimulation.created_at.desc())
        .limit(50)
        .all()
    )
    items = [
        FaultSimulationHistoryItem(
            id=s.id,
            circuit_id=s.circuit_id,
            total_faults=s.total_faults,
            detected_faults=s.detected_faults,
            undetected_faults=s.undetected_faults,
            fault_coverage_pct=s.fault_coverage_pct,
            test_vectors_count=len(s.test_vectors_used),
            fault_details=s.fault_details,
            created_at=s.created_at.isoformat(),
        )
        for s in sims
    ]
    return FaultSimulationListResponse(total=len(items), items=items)
