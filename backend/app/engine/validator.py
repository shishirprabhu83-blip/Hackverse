from __future__ import annotations

from collections import defaultdict, deque
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set, Tuple, Union

from app.core.config import get_settings
from app.core.exceptions import CircuitValidationError
from app.schemas.circuit import (
    CircuitDefinition,
    CircuitValidationResult,
    GateNode,
    GateType,
)

CONSTANT_NETS = {"0", "1"}


@dataclass
class CompiledCircuit:
    """Validated, topologically sorted representation of a combinational circuit."""

    inputs: List[str]
    outputs: List[str]
    gates: List[GateNode]
    gate_by_id: Dict[str, GateNode]
    net_to_gate: Dict[str, GateNode]
    topological_order: List[str]
    warnings: List[str] = field(default_factory=list)


def validate_circuit(
    circuit_data: Union[CircuitDefinition, Dict[str, Any]],
) -> Tuple[CircuitValidationResult, Optional[CompiledCircuit]]:
    """Validate circuit JSON structure, gate arity, net connectivity, and DAG acyclicity."""
    settings = get_settings()
    errors: List[str] = []
    warnings: List[str] = []

    try:
        definition = (
            circuit_data
            if isinstance(circuit_data, CircuitDefinition)
            else CircuitDefinition.model_validate(circuit_data)
        )
    except Exception as exc:
        return (
            CircuitValidationResult(
                is_valid=False,
                errors=[f"Schema error: {exc}"],
            ),
            None,
        )

    if len(definition.gates) > settings.MAX_CIRCUIT_GATES:
        errors.append(
            f"Gate count ({len(definition.gates)}) exceeds maximum allowed ({settings.MAX_CIRCUIT_GATES})."
        )

    # Validate primary inputs
    seen_inputs: Set[str] = set()
    for inp in definition.inputs:
        if inp in CONSTANT_NETS:
            errors.append(f"Primary input name '{inp}' is reserved as a logic constant.")
        elif inp in seen_inputs:
            errors.append(f"Duplicate primary input '{inp}'.")
        seen_inputs.add(inp)

    # Validate primary outputs uniqueness
    seen_outputs: Set[str] = set()
    for out in definition.outputs:
        if out in seen_outputs:
            warnings.append(f"Duplicate primary output '{out}' listed.")
        seen_outputs.add(out)

    # Validate gate IDs, output nets, and arity
    gate_by_id: Dict[str, GateNode] = {}
    net_to_gate: Dict[str, GateNode] = {}

    for gate in definition.gates:
        if gate.id in gate_by_id:
            errors.append(f"Duplicate gate id '{gate.id}'.")
            continue
        gate_by_id[gate.id] = gate

        out_net = gate.effective_output()
        if out_net in CONSTANT_NETS:
            errors.append(f"Gate '{gate.id}' cannot drive reserved constant net '{out_net}'.")
        elif out_net in seen_inputs:
            errors.append(
                f"Gate '{gate.id}' drives net '{out_net}', which collides with a primary input."
            )
        elif out_net in net_to_gate:
            other_gate = net_to_gate[out_net]
            errors.append(
                f"Multi-driver contention on net '{out_net}' driven by both '{other_gate.id}' and '{gate.id}'."
            )
        else:
            net_to_gate[out_net] = gate

        # Gate arity rules
        if gate.type == GateType.NOT:
            if len(gate.inputs) != 1:
                errors.append(
                    f"NOT gate '{gate.id}' must have exactly 1 input, got {len(gate.inputs)}."
                )
        else:
            if len(gate.inputs) < 2:
                errors.append(
                    f"{gate.type.value} gate '{gate.id}' requires at least 2 inputs, got {len(gate.inputs)}."
                )

    available_nets: Set[str] = seen_inputs | set(net_to_gate.keys()) | CONSTANT_NETS

    # Validate gate input references and self-loops
    for gate in definition.gates:
        out_net = gate.effective_output()
        for src in gate.inputs:
            if src == out_net:
                errors.append(f"Self-loop detected on gate '{gate.id}' (net '{out_net}').")
            elif src not in available_nets:
                errors.append(
                    f"Gate '{gate.id}' references undefined input net '{src}'."
                )

    # Validate primary outputs exist
    for out in definition.outputs:
        if out not in available_nets:
            errors.append(f"Primary output '{out}' is not driven by any input or gate.")

    if errors:
        return (
            CircuitValidationResult(
                is_valid=False,
                errors=errors,
                warnings=warnings,
                gate_count=len(definition.gates),
                input_count=len(definition.inputs),
                output_count=len(definition.outputs),
            ),
            None,
        )

    # Topological sort (Kahn's algorithm) for combinational cycle detection
    adj: Dict[str, List[str]] = defaultdict(list)
    in_degree: Dict[str, int] = {gate.id: 0 for gate in definition.gates}

    for gate in definition.gates:
        seen_deps: Set[str] = set()
        for src in gate.inputs:
            if src in net_to_gate:
                driver_id = net_to_gate[src].id
                if driver_id not in seen_deps:
                    adj[driver_id].append(gate.id)
                    in_degree[gate.id] += 1
                    seen_deps.add(driver_id)

    queue: deque[str] = deque(
        gate.id for gate in definition.gates if in_degree[gate.id] == 0
    )
    topo_order: List[str] = []

    while queue:
        curr_id = queue.popleft()
        topo_order.append(curr_id)
        for nxt_id in adj[curr_id]:
            in_degree[nxt_id] -= 1
            if in_degree[nxt_id] == 0:
                queue.append(nxt_id)

    if len(topo_order) != len(definition.gates):
        cycle_gates = [gid for gid, deg in in_degree.items() if deg > 0]
        errors.append(
            f"Combinational feedback loop (cycle) detected involving gates: {', '.join(cycle_gates)}."
        )
        return (
            CircuitValidationResult(
                is_valid=False,
                errors=errors,
                warnings=warnings,
                gate_count=len(definition.gates),
                input_count=len(definition.inputs),
                output_count=len(definition.outputs),
            ),
            None,
        )

    # Detect dangling gates (do not reach any primary output) and unused primary inputs
    reachable_nets: Set[str] = set(definition.outputs)
    reverse_queue: deque[str] = deque(definition.outputs)
    used_inputs: Set[str] = set()
    used_gates: Set[str] = set()

    while reverse_queue:
        net = reverse_queue.popleft()
        if net in seen_inputs:
            used_inputs.add(net)
        elif net in net_to_gate:
            gate = net_to_gate[net]
            used_gates.add(gate.id)
            for src in gate.inputs:
                if src in seen_inputs:
                    used_inputs.add(src)
                if src not in reachable_nets:
                    reachable_nets.add(src)
                    reverse_queue.append(src)

    for gate in definition.gates:
        if gate.id not in used_gates:
            warnings.append(
                f"Gate '{gate.id}' (output '{gate.effective_output()}') does not affect any primary output."
            )
    for inp in definition.inputs:
        if inp not in used_inputs:
            warnings.append(f"Primary input '{inp}' is unused.")

    sorted_gates = [gate_by_id[gid] for gid in topo_order]
    compiled = CompiledCircuit(
        inputs=list(definition.inputs),
        outputs=list(definition.outputs),
        gates=sorted_gates,
        gate_by_id=gate_by_id,
        net_to_gate=net_to_gate,
        topological_order=topo_order,
        warnings=warnings,
    )
    return (
        CircuitValidationResult(
            is_valid=True,
            errors=[],
            warnings=warnings,
            topological_order=topo_order,
            gate_count=len(definition.gates),
            input_count=len(definition.inputs),
            output_count=len(definition.outputs),
        ),
        compiled,
    )


def compile_circuit_or_raise(circuit_data: Union[CircuitDefinition, Dict[str, Any]]) -> CompiledCircuit:
    """Validate and compile a circuit, raising CircuitValidationError if invalid."""
    result, compiled = validate_circuit(circuit_data)
    if not result.is_valid or compiled is None:
        raise CircuitValidationError(
            message="Circuit netlist failed validation.",
            details={"errors": result.errors, "warnings": result.warnings},
        )
    return compiled
