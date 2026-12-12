from __future__ import annotations

from enum import Enum
from typing import Dict, List, Optional

from pydantic import BaseModel, Field


class FaultModelType(str, Enum):
    SA0 = "SA0"
    SA1 = "SA1"
    GATE_MUTATION = "GATE_MUTATION"
    BRIDGING_AND = "BRIDGING_AND"
    BRIDGING_OR = "BRIDGING_OR"


class TestGenStrategy(str, Enum):
    ATPG = "atpg"
    EXHAUSTIVE = "exhaustive"
    RANDOM = "random"


class TestVectorGenRequest(BaseModel):
    strategy: TestGenStrategy = Field(default=TestGenStrategy.ATPG)
    fault_models: List[FaultModelType] = Field(
        default_factory=lambda: [FaultModelType.SA0, FaultModelType.SA1]
    )
    max_vectors: int = Field(default=64, ge=1, le=4096)
    seed: Optional[int] = Field(default=42)
    reduce_vectors: bool = Field(
        default=True, description="Apply greedy set-cover compaction to generated vectors"
    )


class TestVectorReduceRequest(BaseModel):
    vectors: List[Dict[str, int]] = Field(..., min_length=1)
    fault_models: List[FaultModelType] = Field(
        default_factory=lambda: [FaultModelType.SA0, FaultModelType.SA1]
    )


class TestVectorGenResponse(BaseModel):
    circuit_id: str
    strategy: str
    original_count: int
    reduced_count: int
    reduction_pct: float
    vectors: List[Dict[str, int]]
    fault_coverage_pct: float
    detected_faults: int
    total_faults: int
    execution_time_ms: float


class FaultSimulationRequest(BaseModel):
    test_vectors: Optional[List[Dict[str, int]]] = Field(
        default=None,
        description="Test vectors to apply; if omitted, uses ATPG-generated or exhaustive vectors",
    )
    fault_models: List[FaultModelType] = Field(
        default_factory=lambda: [
            FaultModelType.SA0,
            FaultModelType.SA1,
            FaultModelType.GATE_MUTATION,
            FaultModelType.BRIDGING_AND,
        ]
    )
    max_bridging_pairs: int = Field(default=15, ge=0, le=100)


class FaultDetail(BaseModel):
    fault_id: str
    fault_type: FaultModelType
    target: str
    description: str
    detected: bool
    detecting_vector: Optional[Dict[str, int]] = None
    affected_outputs: List[str] = Field(default_factory=list)


class FaultTypeBreakdown(BaseModel):
    fault_type: str
    total: int
    detected: int
    coverage_pct: float


class FaultSimulationResponse(BaseModel):
    simulation_id: str
    circuit_id: str
    total_faults: int
    detected_faults: int
    undetected_faults: int
    fault_coverage_pct: float
    test_vectors_count: int
    test_vectors_used: List[Dict[str, int]]
    breakdown_by_type: List[FaultTypeBreakdown]
    faults: List[FaultDetail]
    execution_time_ms: float
