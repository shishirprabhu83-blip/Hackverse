from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Dict, List, Optional, Set, Tuple

import numpy as np

from app.core.exceptions import LogicDetectiveError
from app.engine.simulator import eval_gate_numpy, evaluate_batch_arrays, vectors_to_matrix
from app.engine.validator import CompiledCircuit
from app.schemas.circuit import GateNode, GateType
from app.schemas.testing import FaultDetail, FaultModelType, FaultTypeBreakdown

GATE_MUTATION_MAP: Dict[GateType, Optional[GateType]] = {
    GateType.AND: GateType.NAND,
    GateType.NAND: GateType.AND,
    GateType.OR: GateType.NOR,
    GateType.NOR: GateType.OR,
    GateType.XOR: GateType.XNOR,
    GateType.XNOR: GateType.XOR,
    GateType.NOT: None,  # Buffer fault (stuck-non-inverting)
}


@dataclass(frozen=True)
class ModeledFault:
    """Internal representation of an injectable single fault."""

    fault_id: str
    fault_type: FaultModelType
    target: str
    description: str
    kind: str  # 'net_sa', 'pin_sa', 'gate_mut', 'bridge'
    net_name: Optional[str] = None
    stuck_val: Optional[int] = None
    gate_id: Optional[str] = None
    pin_index: Optional[int] = None
    mutated_type: Optional[GateType] = None
    bridge_net_a: Optional[str] = None
    bridge_net_b: Optional[str] = None
    bridge_mode: Optional[str] = None  # 'AND' or 'OR'


def _compute_ancestors(compiled: CompiledCircuit) -> Dict[str, Set[str]]:
    """Return ancestor net set for every net to avoid combinational cycles in bridging faults."""
    ancestors: Dict[str, Set[str]] = {inp: set() for inp in compiled.inputs}
    ancestors["0"] = set()
    ancestors["1"] = set()

    for gate in compiled.gates:
        out_net = gate.effective_output()
        anc: Set[str] = set()
        for src in gate.inputs:
            anc.add(src)
            anc |= ancestors.get(src, set())
        ancestors[out_net] = anc
    return ancestors


def enumerate_faults(
    compiled: CompiledCircuit,
    fault_models: List[FaultModelType],
    max_bridging_pairs: int = 15,
) -> List[ModeledFault]:
    """Generate the universe of modeled faults for a compiled circuit."""
    faults: List[ModeledFault] = []
    model_set = set(fault_models)

    # 1. Primary input Stuck-At-0 / Stuck-At-1
    for inp in compiled.inputs:
        if FaultModelType.SA0 in model_set:
            faults.append(
                ModeledFault(
                    fault_id=f"SA0:{inp}",
                    fault_type=FaultModelType.SA0,
                    target=inp,
                    description=f"Primary input '{inp}' stuck-at-0",
                    kind="net_sa",
                    net_name=inp,
                    stuck_val=0,
                )
            )
        if FaultModelType.SA1 in model_set:
            faults.append(
                ModeledFault(
                    fault_id=f"SA1:{inp}",
                    fault_type=FaultModelType.SA1,
                    target=inp,
                    description=f"Primary input '{inp}' stuck-at-1",
                    kind="net_sa",
                    net_name=inp,
                    stuck_val=1,
                )
            )

    # 2. Gate outputs & gate input pins SA0/SA1, plus gate mutation faults
    for gate in compiled.gates:
        out_net = gate.effective_output()

        # Gate input pin faults
        for pin_idx, src_net in enumerate(gate.inputs):
            if src_net in ("0", "1"):
                continue
            if FaultModelType.SA0 in model_set:
                faults.append(
                    ModeledFault(
                        fault_id=f"SA0:{gate.id}.in{pin_idx}({src_net})",
                        fault_type=FaultModelType.SA0,
                        target=f"{gate.id}.in[{pin_idx}]",
                        description=f"Gate '{gate.id}' input pin {pin_idx} ('{src_net}') stuck-at-0",
                        kind="pin_sa",
                        gate_id=gate.id,
                        pin_index=pin_idx,
                        stuck_val=0,
                    )
                )
            if FaultModelType.SA1 in model_set:
                faults.append(
                    ModeledFault(
                        fault_id=f"SA1:{gate.id}.in{pin_idx}({src_net})",
                        fault_type=FaultModelType.SA1,
                        target=f"{gate.id}.in[{pin_idx}]",
                        description=f"Gate '{gate.id}' input pin {pin_idx} ('{src_net}') stuck-at-1",
                        kind="pin_sa",
                        gate_id=gate.id,
                        pin_index=pin_idx,
                        stuck_val=1,
                    )
                )

        # Gate output SA0/SA1
        if FaultModelType.SA0 in model_set:
            faults.append(
                ModeledFault(
                    fault_id=f"SA0:{out_net}",
                    fault_type=FaultModelType.SA0,
                    target=out_net,
                    description=f"Gate '{gate.id}' output '{out_net}' stuck-at-0",
                    kind="net_sa",
                    net_name=out_net,
                    stuck_val=0,
                )
            )
        if FaultModelType.SA1 in model_set:
            faults.append(
                ModeledFault(
                    fault_id=f"SA1:{out_net}",
                    fault_type=FaultModelType.SA1,
                    target=out_net,
                    description=f"Gate '{gate.id}' output '{out_net}' stuck-at-1",
                    kind="net_sa",
                    net_name=out_net,
                    stuck_val=1,
                )
            )

        # Gate-type mutation fault
        if FaultModelType.GATE_MUTATION in model_set:
            mutated = GATE_MUTATION_MAP[gate.type]
            mut_label = mutated.value if mutated else "BUFFER"
            faults.append(
                ModeledFault(
                    fault_id=f"MUT:{gate.id}:{gate.type.value}->{mut_label}",
                    fault_type=FaultModelType.GATE_MUTATION,
                    target=gate.id,
                    description=f"Gate '{gate.id}' mutated from {gate.type.value} to {mut_label}",
                    kind="gate_mut",
                    gate_id=gate.id,
                    mutated_type=mutated,
                )
            )

    # 3. Non-feedback Bridging Faults (wired-AND / wired-OR)
    if (
        FaultModelType.BRIDGING_AND in model_set
        or FaultModelType.BRIDGING_OR in model_set
    ) and max_bridging_pairs > 0:
        ancestors = _compute_ancestors(compiled)
        signal_nets = list(compiled.inputs) + [
            g.effective_output() for g in compiled.gates
        ]
        pairs: List[Tuple[str, str]] = []
        for i in range(len(signal_nets)):
            if len(pairs) >= max_bridging_pairs:
                break
            for j in range(i + 1, len(signal_nets)):
                na, nb = signal_nets[i], signal_nets[j]
                if nb not in ancestors.get(na, set()) and na not in ancestors.get(nb, set()):
                    pairs.append((na, nb))
                    if len(pairs) >= max_bridging_pairs:
                        break

        for na, nb in pairs:
            if FaultModelType.BRIDGING_AND in model_set:
                faults.append(
                    ModeledFault(
                        fault_id=f"BR_AND:{na}&{nb}",
                        fault_type=FaultModelType.BRIDGING_AND,
                        target=f"{na}<->{nb}",
                        description=f"Wired-AND bridging fault between '{na}' and '{nb}'",
                        kind="bridge",
                        bridge_net_a=na,
                        bridge_net_b=nb,
                        bridge_mode="AND",
                    )
                )
            if FaultModelType.BRIDGING_OR in model_set:
                faults.append(
                    ModeledFault(
                        fault_id=f"BR_OR:{na}|{nb}",
                        fault_type=FaultModelType.BRIDGING_OR,
                        target=f"{na}<->{nb}",
                        description=f"Wired-OR bridging fault between '{na}' and '{nb}'",
                        kind="bridge",
                        bridge_net_a=na,
                        bridge_net_b=nb,
                        bridge_mode="OR",
                    )
                )

    return faults


def evaluate_fault_matrix(
    compiled: CompiledCircuit,
    fault: ModeledFault,
    input_matrix: np.ndarray,
) -> Dict[str, np.ndarray]:
    """Evaluate all circuit nets over input_matrix with a single modeled fault injected."""
    n_rows = input_matrix.shape[0]
    input_override: Optional[Dict[str, np.ndarray]] = None

    if fault.kind == "net_sa" and fault.net_name in compiled.inputs:
        assert fault.stuck_val is not None
        fill_fn = np.ones if fault.stuck_val == 1 else np.zeros
        input_override = {fault.net_name: fill_fn(n_rows, dtype=np.uint8)}

    def _gate_eval(
        gate: GateNode,
        in_arrays: List[np.ndarray],
        _nets: Dict[str, np.ndarray],
    ) -> np.ndarray:
        out_net = gate.effective_output()
        if fault.kind == "net_sa" and fault.net_name == out_net:
            assert fault.stuck_val is not None
            return (
                np.ones(n_rows, dtype=np.uint8)
                if fault.stuck_val == 1
                else np.zeros(n_rows, dtype=np.uint8)
            )

        effective_inputs = list(in_arrays)
        if fault.kind == "pin_sa" and fault.gate_id == gate.id:
            assert fault.pin_index is not None and fault.stuck_val is not None
            effective_inputs[fault.pin_index] = (
                np.ones(n_rows, dtype=np.uint8)
                if fault.stuck_val == 1
                else np.zeros(n_rows, dtype=np.uint8)
            )

        if fault.kind == "gate_mut" and fault.gate_id == gate.id:
            if fault.mutated_type is None:
                return effective_inputs[0].copy()
            return eval_gate_numpy(fault.mutated_type, effective_inputs)

        return eval_gate_numpy(gate.type, effective_inputs)

    post_hook = None
    if fault.kind == "bridge":
        assert fault.bridge_net_a and fault.bridge_net_b and fault.bridge_mode
        net_a = fault.bridge_net_a
        net_b = fault.bridge_net_b
        mode = fault.bridge_mode
        applied = False

        def _bridge_hook(_net_name: str, net_vals: Dict[str, np.ndarray]) -> None:
            nonlocal applied
            if not applied and net_a in net_vals and net_b in net_vals:
                bridged = (
                    np.bitwise_and(net_vals[net_a], net_vals[net_b])
                    if mode == "AND"
                    else np.bitwise_or(net_vals[net_a], net_vals[net_b])
                ).astype(np.uint8)
                net_vals[net_a] = bridged
                net_vals[net_b] = bridged.copy()
                applied = True

        post_hook = _bridge_hook

    return evaluate_batch_arrays(
        compiled,
        input_matrix,
        gate_override_fn=_gate_eval,
        input_net_override=input_override,
        post_net_hook=post_hook,
    )


def compute_detection_matrix(
    compiled: CompiledCircuit,
    faults: List[ModeledFault],
    vectors: List[Dict[str, int]],
) -> Tuple[np.ndarray, Dict[Tuple[int, int], List[str]]]:
    """Compute boolean detection matrix of shape (num_vectors, num_faults)."""
    if not vectors:
        raise LogicDetectiveError("At least one test vector is required for fault simulation.")

    input_matrix = vectors_to_matrix(compiled.inputs, vectors)
    golden_nets = evaluate_batch_arrays(compiled, input_matrix)
    n_vectors = len(vectors)
    n_faults = len(faults)

    detection = np.zeros((n_vectors, n_faults), dtype=bool)
    affected_map: Dict[Tuple[int, int], List[str]] = {}

    for f_idx, fault in enumerate(faults):
        faulty_nets = evaluate_fault_matrix(compiled, fault, input_matrix)
        any_diff = np.zeros(n_vectors, dtype=bool)
        per_out_diffs: Dict[str, np.ndarray] = {}

        for out in compiled.outputs:
            diff = golden_nets[out] != faulty_nets[out]
            per_out_diffs[out] = diff
            any_diff |= diff

        detection[:, f_idx] = any_diff
        detecting_rows = np.flatnonzero(any_diff)
        if detecting_rows.size > 0:
            first_row = int(detecting_rows[0])
            affected_map[(first_row, f_idx)] = [
                out for out in compiled.outputs if bool(per_out_diffs[out][first_row])
            ]

    return detection, affected_map


def run_fault_simulation(
    compiled: CompiledCircuit,
    vectors: List[Dict[str, int]],
    fault_models: List[FaultModelType],
    max_bridging_pairs: int = 15,
) -> Dict[str, Any]:
    """Run fault simulation over test vectors and compute coverage & per-fault diagnostics."""
    faults = enumerate_faults(
        compiled,
        fault_models=fault_models,
        max_bridging_pairs=max_bridging_pairs,
    )
    if not faults:
        return {
            "total_faults": 0,
            "detected_faults": 0,
            "undetected_faults": 0,
            "fault_coverage_pct": 100.0,
            "breakdown_by_type": [],
            "faults": [],
        }

    detection_matrix, affected_map = compute_detection_matrix(compiled, faults, vectors)

    fault_details: List[FaultDetail] = []
    type_totals: Dict[str, int] = defaultdict(int)
    type_detected: Dict[str, int] = defaultdict(int)
    detected_count = 0

    for f_idx, fault in enumerate(faults):
        type_totals[fault.fault_type.value] += 1
        detecting_rows = np.flatnonzero(detection_matrix[:, f_idx])
        is_detected = detecting_rows.size > 0

        detecting_vec: Optional[Dict[str, int]] = None
        affected_outs: List[str] = []
        if is_detected:
            detected_count += 1
            type_detected[fault.fault_type.value] += 1
            first_v = int(detecting_rows[0])
            detecting_vec = {k: int(vectors[first_v][k]) for k in compiled.inputs}
            affected_outs = affected_map.get((first_v, f_idx), [])

        fault_details.append(
            FaultDetail(
                fault_id=fault.fault_id,
                fault_type=fault.fault_type,
                target=fault.target,
                description=fault.description,
                detected=is_detected,
                detecting_vector=detecting_vec,
                affected_outputs=affected_outs,
            )
        )

    total_faults = len(faults)
    undetected_count = total_faults - detected_count
    coverage_pct = round((detected_count / total_faults) * 100.0, 2)

    breakdown: List[FaultTypeBreakdown] = []
    for ft_name, total in type_totals.items():
        det = type_detected[ft_name]
        pct = round((det / total) * 100.0, 2) if total > 0 else 100.0
        breakdown.append(
            FaultTypeBreakdown(
                fault_type=ft_name,
                total=total,
                detected=det,
                coverage_pct=pct,
            )
        )

    return {
        "total_faults": total_faults,
        "detected_faults": detected_count,
        "undetected_faults": undetected_count,
        "fault_coverage_pct": coverage_pct,
        "breakdown_by_type": breakdown,
        "faults": fault_details,
    }
