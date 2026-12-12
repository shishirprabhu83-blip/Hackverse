from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field, field_validator


class GateType(str, Enum):
    AND = "AND"
    OR = "OR"
    NOT = "NOT"
    NAND = "NAND"
    NOR = "NOR"
    XOR = "XOR"
    XNOR = "XNOR"


class GateNode(BaseModel):
    """Single combinational logic gate in a circuit netlist."""

    id: str = Field(..., min_length=1, max_length=64, description="Unique gate identifier")
    type: GateType = Field(..., description="Logic gate type")
    inputs: List[str] = Field(..., min_length=1, description="Ordered input net names or '0'/'1'")
    output: Optional[str] = Field(
        default=None,
        min_length=1,
        max_length=64,
        description="Output net name (defaults to gate id if omitted)",
    )

    @field_validator("type", mode="before")
    @classmethod
    def normalize_gate_type(cls, value: Any) -> Any:
        if isinstance(value, str):
            return value.strip().upper()
        return value

    def effective_output(self) -> str:
        return self.output if self.output else self.id


class CircuitDefinition(BaseModel):
    """JSON representation of a combinational digital logic circuit."""

    inputs: List[str] = Field(..., min_length=1, description="Primary input net names")
    outputs: List[str] = Field(..., min_length=1, description="Primary output net names")
    gates: List[GateNode] = Field(default_factory=list, description="List of logic gates")

    model_config = {
        "json_schema_extra": {
            "example": {
                "inputs": ["A", "B", "Cin"],
                "outputs": ["Sum", "Cout"],
                "gates": [
                    {"id": "G1", "type": "XOR", "inputs": ["A", "B"], "output": "S1"},
                    {"id": "G2", "type": "XOR", "inputs": ["S1", "Cin"], "output": "Sum"},
                    {"id": "G3", "type": "AND", "inputs": ["A", "B"], "output": "C1"},
                    {"id": "G4", "type": "AND", "inputs": ["S1", "Cin"], "output": "C2"},
                    {"id": "G5", "type": "OR", "inputs": ["C1", "C2"], "output": "Cout"},
                ],
            }
        }
    }


class CircuitValidationResult(BaseModel):
    is_valid: bool
    errors: List[str] = Field(default_factory=list)
    warnings: List[str] = Field(default_factory=list)
    topological_order: List[str] = Field(default_factory=list)
    gate_count: int = 0
    input_count: int = 0
    output_count: int = 0


class CircuitCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    circuit_json: CircuitDefinition


class CircuitUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = Field(default=None, max_length=2000)
    circuit_json: Optional[CircuitDefinition] = None


class CircuitResponse(BaseModel):
    id: str
    owner_id: str
    name: str
    description: str
    circuit_json: Dict[str, Any]
    input_names: List[str]
    output_names: List[str]
    gate_count: int
    logic_depth: int
    estimated_delay_ns: float
    is_valid: bool
    validation_errors: List[str]
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class CircuitListResponse(BaseModel):
    total: int
    items: List[CircuitResponse]
