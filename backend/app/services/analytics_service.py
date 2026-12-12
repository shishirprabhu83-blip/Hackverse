from __future__ import annotations

from collections import defaultdict
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from app.engine.timing import analyze_timing
from app.engine.validator import validate_circuit
from app.models.circuit import Circuit
from app.models.fault_simulation import FaultSimulation
from app.models.report import ReportRecord
from app.models.verification_run import VerificationRun
from app.schemas.analysis import (
    AnalyticsOverviewResponse,
    CircuitAnalyticsResponse,
    RecentRunSummary,
)
from app.services.circuit_service import get_owned_circuit


def get_analytics_overview(db: Session, user_id: str) -> AnalyticsOverviewResponse:
    """Compute portfolio-level verification, fault coverage, and circuit complexity metrics."""
    circuits = db.query(Circuit).filter(Circuit.owner_id == user_id).all()
    runs = (
        db.query(VerificationRun)
        .filter(VerificationRun.user_id == user_id)
        .order_by(VerificationRun.created_at.desc())
        .all()
    )
    fault_sims = db.query(FaultSimulation).filter(FaultSimulation.user_id == user_id).all()

    total_circuits = len(circuits)
    valid_circuits = sum(1 for c in circuits if c.is_valid)

    gate_type_totals: Dict[str, int] = defaultdict(int)
    for c in circuits:
        for gate in c.circuit_json.get("gates", []):
            gtype = str(gate.get("type", "UNKNOWN")).upper()
            gate_type_totals[gtype] += 1

    avg_gate_count = (
        round(sum(c.gate_count for c in circuits) / total_circuits, 2)
        if total_circuits > 0
        else 0.0
    )
    avg_logic_depth = (
        round(sum(c.logic_depth for c in circuits) / total_circuits, 2)
        if total_circuits > 0
        else 0.0
    )
    avg_delay = (
        round(sum(c.estimated_delay_ns for c in circuits) / total_circuits, 4)
        if total_circuits > 0
        else 0.0
    )

    verifiable_runs = [r for r in runs if r.passed is not None]
    passed_runs = sum(1 for r in verifiable_runs if r.passed)
    pass_rate = (
        round((passed_runs / len(verifiable_runs)) * 100.0, 2)
        if verifiable_runs
        else 0.0
    )

    avg_fault_cov = (
        round(sum(fs.fault_coverage_pct for fs in fault_sims) / len(fault_sims), 2)
        if fault_sims
        else 0.0
    )

    recent: List[RecentRunSummary] = [
        RecentRunSummary(
            id=r.id,
            circuit_id=r.circuit_id,
            run_type=r.run_type,
            passed=r.passed,
            summary=r.summary,
            execution_time_ms=r.execution_time_ms,
            created_at=r.created_at.isoformat(),
        )
        for r in runs[:10]
    ]

    return AnalyticsOverviewResponse(
        total_circuits=total_circuits,
        valid_circuits=valid_circuits,
        total_verification_runs=len(runs),
        verification_pass_rate_pct=pass_rate,
        total_fault_simulations=len(fault_sims),
        average_fault_coverage_pct=avg_fault_cov,
        average_gate_count=avg_gate_count,
        average_logic_depth=avg_logic_depth,
        average_critical_path_delay_ns=avg_delay,
        gate_type_totals=dict(gate_type_totals),
        recent_runs=recent,
    )


def get_circuit_analytics(
    db: Session, circuit_id: str, user_id: str
) -> CircuitAnalyticsResponse:
    """Compute detailed analytics for a single owned circuit."""
    circuit = get_owned_circuit(db, circuit_id, user_id)

    runs = (
        db.query(VerificationRun)
        .filter(VerificationRun.circuit_id == circuit.id)
        .all()
    )
    fault_sims = (
        db.query(FaultSimulation)
        .filter(FaultSimulation.circuit_id == circuit.id)
        .order_by(FaultSimulation.created_at.desc())
        .all()
    )
    reports_count = (
        db.query(ReportRecord).filter(ReportRecord.circuit_id == circuit.id).count()
    )

    verifiable = [r for r in runs if r.passed is not None]
    passed = sum(1 for r in verifiable if r.passed)
    pass_rate = round((passed / len(verifiable)) * 100.0, 2) if verifiable else 0.0

    latest_cov: Optional[float] = fault_sims[0].fault_coverage_pct if fault_sims else None
    best_cov: Optional[float] = (
        max(fs.fault_coverage_pct for fs in fault_sims) if fault_sims else None
    )

    _, compiled = validate_circuit(circuit.circuit_json)
    gate_dist: Dict[str, int] = {}
    if compiled is not None:
        gate_dist = analyze_timing(compiled)["gate_type_distribution"]

    return CircuitAnalyticsResponse(
        circuit_id=circuit.id,
        circuit_name=circuit.name,
        gate_count=circuit.gate_count,
        logic_depth=circuit.logic_depth,
        estimated_delay_ns=circuit.estimated_delay_ns,
        total_verification_runs=len(runs),
        passed_verification_runs=passed,
        verification_pass_rate_pct=pass_rate,
        total_fault_simulations=len(fault_sims),
        latest_fault_coverage_pct=latest_cov,
        best_fault_coverage_pct=best_cov,
        total_reports_generated=reports_count,
        gate_type_distribution=gate_dist,
    )
