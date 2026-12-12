from __future__ import annotations

from typing import Any, Dict, List, Optional, Tuple

import numpy as np
import sympy as sp
from sympy.logic.boolalg import And, Boolean, Not, Or, Xor
from sympy.logic.inference import satisfiable

from app.core.config import get_settings
from app.core.exceptions import LogicDetectiveError
from app.engine.fault_simulator import (
    ModeledFault,
    compute_detection_matrix,
    enumerate_faults,
)
from app.engine.simulator import build_exhaustive_input_matrix
from app.engine.sympy_utils import circuit_to_sympy
from app.engine.validator import CompiledCircuit
from app.schemas.circuit import GateType
from app.schemas.testing import FaultModelType, TestGenStrategy


def _gate_to_sympy(gate_type: GateType, args: List[Boolean]) -> Boolean:
    if gate_type == GateType.AND:
        return And(*args)
    if gate_type == GateType.OR:
        return Or(*args)
    if gate_type == GateType.NOT:
        return Not(args[0])
    if gate_type == GateType.NAND:
        return Not(And(*args))
    if gate_type == GateType.NOR:
        return Not(Or(*args))
    if gate_type == GateType.XOR:
        return Xor(*args)
    if gate_type == GateType.XNOR:
        return Not(Xor(*args))
    raise LogicDetectiveError(f"Unsupported gate type: {gate_type}")


def _faulty_circuit_to_sympy(compiled: CompiledCircuit, fault: ModeledFault) -> Dict[str, Boolean]:
    """Build symbolic SymPy output expressions for a circuit under a single modeled fault."""
    net_exprs: Dict[str, Boolean] = {"0": sp.false, "1": sp.true}
    for inp in compiled.inputs:
        if fault.kind == "net_sa" and fault.net_name == inp:
            net_exprs[inp] = sp.true if fault.stuck_val == 1 else sp.false
        else:
            net_exprs[inp] = sp.Symbol(inp, boolean=True)

    bridge_applied = False
    for gate in compiled.gates:
        out_net = gate.effective_output()
        if fault.kind == "net_sa" and fault.net_name == out_net:
            net_exprs[out_net] = sp.true if fault.stuck_val == 1 else sp.false
        else:
            args = [net_exprs[src] for src in gate.inputs]
            if fault.kind == "pin_sa" and fault.gate_id == gate.id:
                assert fault.pin_index is not None
                args[fault.pin_index] = sp.true if fault.stuck_val == 1 else sp.false

            if fault.kind == "gate_mut" and fault.gate_id == gate.id:
                if fault.mutated_type is None:
                    net_exprs[out_net] = args[0]
                else:
                    net_exprs[out_net] = _gate_to_sympy(fault.mutated_type, args)
            else:
                net_exprs[out_net] = _gate_to_sympy(gate.type, args)

        if (
            fault.kind == "bridge"
            and not bridge_applied
            and fault.bridge_net_a in net_exprs
            and fault.bridge_net_b in net_exprs
        ):
            ea = net_exprs[fault.bridge_net_a]
            eb = net_exprs[fault.bridge_net_b]
            bridged = And(ea, eb) if fault.bridge_mode == "AND" else Or(ea, eb)
            net_exprs[fault.bridge_net_a] = bridged
            net_exprs[fault.bridge_net_b] = bridged
            bridge_applied = True

    return {out: net_exprs[out] for out in compiled.outputs}


def reduce_test_vectors(
    compiled: CompiledCircuit,
    vectors: List[Dict[str, int]],
    fault_models: List[FaultModelType],
) -> Tuple[List[Dict[str, int]], int, int, float]:
    """Compact test vectors via greedy set-cover while preserving full achievable fault coverage."""
    if not vectors:
        raise LogicDetectiveError("Cannot reduce an empty vector list.")

    # Deduplicate identical vectors first while preserving order
    unique_vectors: List[Dict[str, int]] = []
    seen_keys: set[Tuple[int, ...]] = set()
    for vec in vectors:
        key = tuple(int(vec[name]) for name in compiled.inputs)
        if key not in seen_keys:
            seen_keys.add(key)
            unique_vectors.append({name: int(vec[name]) for name in compiled.inputs})

    faults = enumerate_faults(compiled, fault_models=fault_models, max_bridging_pairs=10)
    if not faults:
        return unique_vectors[:1], 0, 0, 100.0

    det_matrix, _ = compute_detection_matrix(compiled, faults, unique_vectors)
    total_faults = len(faults)
    achievable_mask = np.any(det_matrix, axis=0)
    total_achievable = int(np.sum(achievable_mask))

    if total_achievable == 0:
        return unique_vectors[:1], 0, total_faults, 0.0

    uncovered = achievable_mask.copy()
    selected_indices: List[int] = []
    remaining_rows = set(range(len(unique_vectors)))

    while np.any(uncovered) and remaining_rows:
        best_idx = -1
        best_gain = 0
        for r_idx in remaining_rows:
            gain = int(np.sum(det_matrix[r_idx] & uncovered))
            if gain > best_gain:
                best_gain = gain
                best_idx = r_idx
        if best_idx == -1 or best_gain == 0:
            break
        selected_indices.append(best_idx)
        uncovered &= ~det_matrix[best_idx]
        remaining_rows.remove(best_idx)

    # Reverse-order redundancy pruning
    final_indices: List[int] = []
    for idx in range(len(selected_indices)):
        candidate = [selected_indices[j] for j in range(len(selected_indices)) if j != idx]
        if not candidate:
            final_indices.append(selected_indices[idx])
            continue
        # Only drop if remaining final + unvisited still cover achievable_mask
        test_set = final_indices + selected_indices[idx + 1 :]
        if test_set and np.array_equal(np.any(det_matrix[test_set], axis=0), achievable_mask):
            continue
        final_indices.append(selected_indices[idx])

    reduced_vectors = [unique_vectors[i] for i in final_indices]
    coverage_pct = round((total_achievable / total_faults) * 100.0, 2)
    return reduced_vectors, total_achievable, total_faults, coverage_pct


def generate_test_vectors(
    compiled: CompiledCircuit,
    strategy: TestGenStrategy = TestGenStrategy.ATPG,
    fault_models: Optional[List[FaultModelType]] = None,
    max_vectors: int = 64,
    seed: Optional[int] = 42,
    reduce_vectors: bool = True,
) -> Dict[str, Any]:
    """Generate and optionally compact test vectors using ATPG (SAT), exhaustive, or random methods."""
    models = fault_models or [FaultModelType.SA0, FaultModelType.SA1]
    settings = get_settings()
    n_inputs = len(compiled.inputs)

    raw_vectors: List[Dict[str, int]] = []

    if strategy == TestGenStrategy.EXHAUSTIVE:
        if n_inputs > settings.MAX_TRUTH_TABLE_INPUTS:
            raise LogicDetectiveError(
                f"Exhaustive test generation supports up to {settings.MAX_TRUTH_TABLE_INPUTS} inputs."
            )
        matrix = build_exhaustive_input_matrix(n_inputs)
        limit = min(matrix.shape[0], max_vectors)
        for r in range(limit):
            raw_vectors.append(
                {name: int(matrix[r, c]) for c, name in enumerate(compiled.inputs)}
            )

    elif strategy == TestGenStrategy.RANDOM:
        rng = np.random.default_rng(seed)
        if n_inputs <= 10 and (1 << n_inputs) <= max_vectors:
            matrix = build_exhaustive_input_matrix(n_inputs)
            perm = rng.permutation(matrix.shape[0])
            matrix = matrix[perm]
        else:
            matrix = rng.integers(0, 2, size=(max_vectors, n_inputs), dtype=np.uint8)
        for r in range(matrix.shape[0]):
            raw_vectors.append(
                {name: int(matrix[r, c]) for c, name in enumerate(compiled.inputs)}
            )

    else:
        # Fault-oriented ATPG using SymPy SAT on Boolean difference Xor(good, faulty)
        faults = enumerate_faults(compiled, fault_models=models, max_bridging_pairs=10)
        golden_exprs = circuit_to_sympy(compiled)
        seen_keys: set[Tuple[int, ...]] = set()

        for fault in faults:
            if len(raw_vectors) >= max_vectors * 4:
                break
            faulty_exprs = _faulty_circuit_to_sympy(compiled, fault)

            for out_name in compiled.outputs:
                diff = Xor(golden_exprs[out_name], faulty_exprs[out_name])
                sat_model = satisfiable(diff)
                if sat_model is not False:
                    vec = {
                        inp: (1 if sat_model.get(sp.Symbol(inp, boolean=True), False) else 0)
                        for inp in compiled.inputs
                    }
                    key = tuple(vec[inp] for inp in compiled.inputs)
                    if key not in seen_keys:
                        seen_keys.add(key)
                        raw_vectors.append(vec)
                    break

        if not raw_vectors:
            raw_vectors.append({inp: 0 for inp in compiled.inputs})

    original_count = len(raw_vectors)

    if reduce_vectors:
        final_vectors, detected_faults, total_faults, coverage_pct = reduce_test_vectors(
            compiled, raw_vectors, fault_models=models
        )
    else:
        faults = enumerate_faults(compiled, fault_models=models, max_bridging_pairs=10)
        total_faults = len(faults)
        if total_faults > 0:
            det_matrix, _ = compute_detection_matrix(compiled, faults, raw_vectors)
            detected_faults = int(np.sum(np.any(det_matrix, axis=0)))
            coverage_pct = round((detected_faults / total_faults) * 100.0, 2)
        else:
            detected_faults = 0
            coverage_pct = 100.0
        final_vectors = raw_vectors

    final_vectors = final_vectors[:max_vectors]
    reduced_count = len(final_vectors)
    reduction_pct = (
        round(((original_count - reduced_count) / original_count) * 100.0, 2)
        if original_count > 0
        else 0.0
    )

    return {
        "strategy": strategy.value,
        "original_count": original_count,
        "reduced_count": reduced_count,
        "reduction_pct": max(0.0, reduction_pct),
        "vectors": final_vectors,
        "fault_coverage_pct": coverage_pct,
        "detected_faults": detected_faults,
        "total_faults": total_faults,
    }
