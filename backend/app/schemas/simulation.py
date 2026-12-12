from __future__ import annotations

from typing import Dict, List, Optional

from pydantic import BaseModel, Field, field_validator

from app.schemas.circuit import CircuitDefinition


class SimulateRequest(BaseModel):
    """Evaluate circuit outputs for a single vector or batch of input vectors."""

    inputs: Optional[Dict[str, int]] = Field(
        default=None, description="Single input vector mapping input net name to 0 or 1"
    )
    vectors: Optional[List[Dict[str, int]]] = Field(
        default=None, description="Optional batch of input vectors"
    )

    @field_validator("inputs")
    @classmethod
    def check_single_bits(cls, value: Optional[Dict[str, int]]) -> Optional[Dict[str, int]]:
        if value is not None:
            for k, v in value.items():
                if v not in (0, 1):
                    raise ValueError(f"Input '{k}' must be binary 0 or 1, got {v}.")
        return value

    @field_validator("vectors")
    @classmethod
    def check_batch_bits(
        cls, value: Optional[List[Dict[str, int]]]
    ) -> Optional[List[Dict[str, int]]]:
        if value is not None:
            for idx, vec in enumerate(value):
                for k, v in vec.items():
                    if v not in (0, 1):
                        raise ValueError(f"Vector[{idx}] input '{k}' must be 0 or 1, got {v}.")
        return value


class SimulationTraceItem(BaseModel):
    inputs: Dict[str, int]
    outputs: Dict[str, int]
    node_values: Dict[str, int]


class SimulateResponse(BaseModel):
    circuit_id: str
    results: List[SimulationTraceItem]
    execution_time_ms: float


class TruthTableRow(BaseModel):
    inputs: Dict[str, int]
    outputs: Dict[str, int]


class TruthTableResponse(BaseModel):
    circuit_id: str
    input_names: List[str]
    output_names: List[str]
    total_rows: int
    rows: List[TruthTableRow]
    execution_time_ms: float


class ExpectedTruthRow(BaseModel):
    inputs: Dict[str, int]
    expected_outputs: Dict[str, int]


class VerifySpecRequest(BaseModel):
    """Verify circuit against Boolean expressions, expected truth rows, or a reference circuit."""

    expected_expressions: Optional[Dict[str, str]] = Field(
        default=None,
        description="Map of output name -> Boolean expression (e.g. 'A ^ B ^ Cin')",
    )
    expected_truth_table: Optional[List[ExpectedTruthRow]] = Field(
        default=None,
        description="Expected input->output rows to verify against",
    )
    reference_circuit: Optional[CircuitDefinition] = Field(
        default=None,
        description="Optional golden reference circuit JSON",
    )


class VerificationMismatch(BaseModel):
    inputs: Dict[str, int]
    expected: Dict[str, int]
    actual: Dict[str, int]


class VerifySpecResponse(BaseModel):
    circuit_id: str
    passed: bool
    mode: str
    total_cases_checked: int
    passed_cases: int
    failed_cases: int
    accuracy_pct: float
    mismatches: List[VerificationMismatch]
    summary: str
    execution_time_ms: float


class EquivalenceRequest(BaseModel):
    """Check formal functional equivalence between two circuits or a target circuit."""

    target_circuit_id: Optional[str] = None
    target_circuit_json: Optional[CircuitDefinition] = None
    target_expressions: Optional[Dict[str, str]] = None


class OutputEquivalenceDetail(BaseModel):
    output_name: str
    equivalent: bool
    counterexample: Optional[Dict[str, int]] = None
    expected_value_at_counterexample: Optional[int] = None
    actual_value_at_counterexample: Optional[int] = None


class EquivalenceResponse(BaseModel):
    equivalent: bool
    checked_outputs: List[OutputEquivalenceDetail]
    summary: str
    execution_time_ms: float
