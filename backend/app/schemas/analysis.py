from __future__ import annotations

from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


class SimplifyRequest(BaseModel):
    form: Literal["dnf", "cnf", "both"] = Field(
        default="dnf",
        description="Boolean minimization target: 'dnf' (SOP), 'cnf' (POS), or 'both'",
    )
    synthesize_netlist: bool = Field(
        default=True, description="Generate an optimized gate netlist from simplified expressions"
    )


class OutputSimplification(BaseModel):
    output_name: str
    original_expression: str
    simplified_dnf: str
    simplified_cnf: str
    original_literal_count: int
    simplified_literal_count: int
    literal_reduction_pct: float


class SimplifyResponse(BaseModel):
    circuit_id: str
    outputs: List[OutputSimplification]
    total_original_literals: int
    total_simplified_literals: int
    overall_reduction_pct: float
    simplified_circuit_json: Dict[str, Any] = Field(default_factory=dict)
    simplified_gate_count: int = 0
    execution_time_ms: float


class CriticalPathNode(BaseModel):
    node_id: str
    node_type: str
    level: int
    intrinsic_delay_ns: float
    fanout: int
    fanout_delay_ns: float
    node_delay_ns: float
    cumulative_arrival_ns: float


class TimingAnalysisResponse(BaseModel):
    circuit_id: str
    gate_count: int
    logic_depth: int
    estimated_critical_path_delay_ns: float
    critical_path: List[CriticalPathNode]
    gate_type_distribution: Dict[str, int]
    level_width_distribution: Dict[int, int]
    max_fanout: int
    average_fanout: float
    node_timings: List[CriticalPathNode]


class RecentRunSummary(BaseModel):
    id: str
    circuit_id: str
    run_type: str
    passed: Optional[bool]
    summary: str
    execution_time_ms: float
    created_at: str


class AnalyticsOverviewResponse(BaseModel):
    total_circuits: int
    valid_circuits: int
    total_verification_runs: int
    verification_pass_rate_pct: float
    total_fault_simulations: int
    average_fault_coverage_pct: float
    average_gate_count: float
    average_logic_depth: float
    average_critical_path_delay_ns: float
    gate_type_totals: Dict[str, int]
    recent_runs: List[RecentRunSummary]


class CircuitAnalyticsResponse(BaseModel):
    circuit_id: str
    circuit_name: str
    gate_count: int
    logic_depth: int
    estimated_delay_ns: float
    total_verification_runs: int
    passed_verification_runs: int
    verification_pass_rate_pct: float
    total_fault_simulations: int
    latest_fault_coverage_pct: Optional[float]
    best_fault_coverage_pct: Optional[float]
    total_reports_generated: int
    gate_type_distribution: Dict[str, int]


class VerificationRunHistoryItem(BaseModel):
    id: str
    circuit_id: str
    circuit_name: str
    run_type: str
    status: str
    passed: Optional[bool]
    summary: str
    input_payload: Dict[str, Any]
    result_payload: Dict[str, Any]
    execution_time_ms: float
    created_at: str


class VerificationRunListResponse(BaseModel):
    total: int
    items: List[VerificationRunHistoryItem]


class FaultSimulationHistoryItem(BaseModel):
    id: str
    circuit_id: str
    total_faults: int
    detected_faults: int
    undetected_faults: int
    fault_coverage_pct: float
    test_vectors_count: int
    fault_details: Dict[str, Any]
    created_at: str


class FaultSimulationListResponse(BaseModel):
    total: int
    items: List[FaultSimulationHistoryItem]
