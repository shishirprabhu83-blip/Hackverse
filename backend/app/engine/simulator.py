from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Tuple

import numpy as np

from app.core.config import get_settings
from app.core.exceptions import LogicDetectiveError
from app.engine.sympy_utils import eval_sympy_numpy, parse_boolean_expression
from app.engine.validator import CompiledCircuit, compile_circuit_or_raise
from app.schemas.circuit import GateNode, GateType
from app.schemas.simulation import (
    ExpectedTruthRow,
    SimulationTraceItem,
    TruthTableRow,
    VerificationMismatch,
)


def eval_gate_numpy(gate_type: GateType, arrays: List[np.ndarray]) -> np.ndarray:
    """Evaluate a combinational gate over aligned NumPy uint8 (0/1) arrays."""
    if gate_type == GateType.NOT:
        return (1 - arrays[0]).astype(np.uint8)

    if gate_type in (GateType.AND, GateType.NAND):
        acc = arrays[0].copy()
        for arr in arrays[1:]:
            acc = np.bitwise_and(acc, arr)
        return acc if gate_type == GateType.AND else (1 - acc).astype(np.uint8)

    if gate_type in (GateType.OR, GateType.NOR):
        acc = arrays[0].copy()
        for arr in arrays[1:]:
            acc = np.bitwise_or(acc, arr)
        return acc if gate_type == GateType.OR else (1 - acc).astype(np.uint8)

    if gate_type in (GateType.XOR, GateType.XNOR):
        acc = arrays[0].copy()
        for arr in arrays[1:]:
            acc = np.bitwise_xor(acc, arr)
        return acc if gate_type == GateType.XOR else (1 - acc).astype(np.uint8)

    raise LogicDetectiveError(f"Unsupported gate type: {gate_type}")


def vectors_to_matrix(input_names: List[str], vectors: List[Dict[str, int]]) -> np.ndarray:
    """Convert a list of input-assignment dictionaries into a (M, K) uint8 NumPy matrix."""
    if not vectors:
        return np.zeros((0, len(input_names)), dtype=np.uint8)

    rows: List[List[int]] = []
    for idx, vec in enumerate(vectors):
        missing = [name for name in input_names if name not in vec]
        if missing:
            raise LogicDetectiveError(
                f"Vector at index {idx} is missing required primary inputs: {missing}."
            )
        row = []
        for name in input_names:
            val = vec[name]
            if val not in (0, 1):
                raise LogicDetectiveError(
                    f"Vector[{idx}] input '{name}' must be 0 or 1, got {val}."
                )
            row.append(int(val))
        rows.append(row)
    return np.array(rows, dtype=np.uint8)


def evaluate_batch_arrays(
    compiled: CompiledCircuit,
    input_matrix: np.ndarray,
    gate_override_fn: Optional[
        Callable[[GateNode, List[np.ndarray], Dict[str, np.ndarray]], np.ndarray]
    ] = None,
    input_net_override: Optional[Dict[str, np.ndarray]] = None,
    post_net_hook: Optional[Callable[[str, Dict[str, np.ndarray]], None]] = None,
) -> Dict[str, np.ndarray]:
    """Evaluate all circuit nets in topological order over a (M, K) NumPy matrix."""
    n_rows = input_matrix.shape[0]
    net_values: Dict[str, np.ndarray] = {
        "0": np.zeros(n_rows, dtype=np.uint8),
        "1": np.ones(n_rows, dtype=np.uint8),
    }

    for idx, inp_name in enumerate(compiled.inputs):
        if input_net_override and inp_name in input_net_override:
            net_values[inp_name] = input_net_override[inp_name]
        else:
            net_values[inp_name] = input_matrix[:, idx].astype(np.uint8)
        if post_net_hook:
            post_net_hook(inp_name, net_values)

    for gate in compiled.gates:
        out_net = gate.effective_output()
        if gate_override_fn is not None:
            val = gate_override_fn(
                gate,
                [net_values[src] for src in gate.inputs],
                net_values,
            )
        else:
            val = eval_gate_numpy(gate.type, [net_values[src] for src in gate.inputs])
        net_values[out_net] = val
        if post_net_hook:
            post_net_hook(out_net, net_values)

    return net_values


def simulate_vectors(
    compiled: CompiledCircuit,
    vectors: List[Dict[str, int]],
) -> List[SimulationTraceItem]:
    """Simulate a circuit for one or more explicit binary input vectors."""
    if not vectors:
        raise LogicDetectiveError("At least one input vector must be provided for simulation.")

    matrix = vectors_to_matrix(compiled.inputs, vectors)
    net_values = evaluate_batch_arrays(compiled, matrix)

    results: List[SimulationTraceItem] = []
    for row_idx, vec in enumerate(vectors):
        clean_inputs = {k: int(vec[k]) for k in compiled.inputs}
        clean_outputs = {out: int(net_values[out][row_idx]) for out in compiled.outputs}
        node_vals = {
            net: int(arr[row_idx])
            for net, arr in net_values.items()
            if net not in ("0", "1")
        }
        results.append(
            SimulationTraceItem(
                inputs=clean_inputs,
                outputs=clean_outputs,
                node_values=node_vals,
            )
        )
    return results


def build_exhaustive_input_matrix(num_inputs: int) -> np.ndarray:
    """Generate the complete 2^N binary input matrix using NumPy bit shifting."""
    n_rows = 1 << num_inputs
    indices = np.arange(n_rows, dtype=np.uint32)[:, None]
    shifts = np.arange(num_inputs - 1, -1, -1, dtype=np.uint32)[None, :]
    return ((indices >> shifts) & 1).astype(np.uint8)


def generate_truth_table(compiled: CompiledCircuit) -> List[TruthTableRow]:
    """Generate the complete exhaustive truth table for a compiled circuit."""
    settings = get_settings()
    n_inputs = len(compiled.inputs)
    if n_inputs > settings.MAX_TRUTH_TABLE_INPUTS:
        raise LogicDetectiveError(
            f"Truth table generation supports at most {settings.MAX_TRUTH_TABLE_INPUTS} inputs "
            f"(2^{n_inputs} rows is too large)."
        )

    matrix = build_exhaustive_input_matrix(n_inputs)
    net_values = evaluate_batch_arrays(compiled, matrix)

    rows: List[TruthTableRow] = []
    n_rows = matrix.shape[0]
    for r in range(n_rows):
        in_dict = {name: int(matrix[r, c]) for c, name in enumerate(compiled.inputs)}
        out_dict = {out: int(net_values[out][r]) for out in compiled.outputs}
        rows.append(TruthTableRow(inputs=in_dict, outputs=out_dict))
    return rows


def verify_against_specification(
    compiled: CompiledCircuit,
    expected_expressions: Optional[Dict[str, str]] = None,
    expected_truth_table: Optional[List[ExpectedTruthRow]] = None,
    reference_circuit_json: Optional[Dict[str, Any]] = None,
    max_mismatches: int = 25,
) -> Dict[str, Any]:
    """Verify circuit functionality against expressions, expected truth rows, or a golden circuit."""
    modes_provided = sum(
        1
        for x in (expected_expressions, expected_truth_table, reference_circuit_json)
        if x is not None
    )
    if modes_provided != 1:
        raise LogicDetectiveError(
            "Provide exactly one verification target: expected_expressions, "
            "expected_truth_table, or reference_circuit."
        )

    mismatches: List[VerificationMismatch] = []

    if expected_truth_table is not None:
        vectors = [row.inputs for row in expected_truth_table]
        matrix = vectors_to_matrix(compiled.inputs, vectors)
        actual_nets = evaluate_batch_arrays(compiled, matrix)

        passed_cases = 0
        for idx, row in enumerate(expected_truth_table):
            actual_out = {out: int(actual_nets[out][idx]) for out in compiled.outputs}
            expected_out = row.expected_outputs
            row_ok = all(
                out in actual_out and actual_out[out] == expected_out[out]
                for out in expected_out
            )
            if row_ok:
                passed_cases += 1
            elif len(mismatches) < max_mismatches:
                mismatches.append(
                    VerificationMismatch(
                        inputs={k: int(row.inputs[k]) for k in compiled.inputs},
                        expected={k: int(v) for k, v in expected_out.items()},
                        actual=actual_out,
                    )
                )

        total = len(expected_truth_table)
        failed = total - passed_cases
        accuracy = round((passed_cases / total) * 100.0, 2) if total > 0 else 100.0
        return {
            "mode": "truth_table",
            "passed": failed == 0,
            "total_cases_checked": total,
            "passed_cases": passed_cases,
            "failed_cases": failed,
            "accuracy_pct": accuracy,
            "mismatches": mismatches,
            "summary": (
                f"All {total} truth-table test cases passed."
                if failed == 0
                else f"Verification failed on {failed}/{total} truth-table rows ({accuracy}% match)."
            ),
        }

    settings = get_settings()
    n_inputs = len(compiled.inputs)
    if n_inputs > settings.MAX_TRUTH_TABLE_INPUTS:
        raise LogicDetectiveError(
            f"Exhaustive specification verification supports up to {settings.MAX_TRUTH_TABLE_INPUTS} inputs."
        )

    matrix = build_exhaustive_input_matrix(n_inputs)
    actual_nets = evaluate_batch_arrays(compiled, matrix)
    n_rows = matrix.shape[0]

    if expected_expressions is not None:
        missing_outs = [o for o in expected_expressions if o not in compiled.outputs]
        if missing_outs:
            raise LogicDetectiveError(
                f"Target outputs {missing_outs} do not exist in circuit outputs {compiled.outputs}."
            )
        target_outputs = list(expected_expressions.keys())
        expected_arrays = {
            out_name: eval_sympy_numpy(
                parse_boolean_expression(expr_str, compiled.inputs),
                compiled.inputs,
                matrix,
            )
            for out_name, expr_str in expected_expressions.items()
        }
        mode = "boolean_expressions"
    else:
        ref_compiled = compile_circuit_or_raise(reference_circuit_json or {})
        if set(ref_compiled.inputs) != set(compiled.inputs):
            raise LogicDetectiveError(
                f"Reference circuit inputs {ref_compiled.inputs} do not match circuit inputs {compiled.inputs}."
            )
        missing_outs = [o for o in compiled.outputs if o not in ref_compiled.outputs]
        if missing_outs:
            raise LogicDetectiveError(
                f"Reference circuit is missing outputs {missing_outs}."
            )
        # Align reference input columns to compiled.inputs order
        col_indices = [compiled.inputs.index(name) for name in ref_compiled.inputs]
        ref_matrix = matrix[:, col_indices]
        ref_nets = evaluate_batch_arrays(ref_compiled, ref_matrix)
        target_outputs = compiled.outputs
        expected_arrays = {out: ref_nets[out] for out in target_outputs}
        mode = "reference_circuit"

    row_match = np.ones(n_rows, dtype=bool)
    for out in target_outputs:
        row_match &= actual_nets[out] == expected_arrays[out]

    passed_cases = int(np.sum(row_match))
    failed_cases = int(n_rows - passed_cases)
    mismatch_indices = np.flatnonzero(~row_match)[:max_mismatches]

    for idx in mismatch_indices:
        r = int(idx)
        mismatches.append(
            VerificationMismatch(
                inputs={name: int(matrix[r, c]) for c, name in enumerate(compiled.inputs)},
                expected={out: int(expected_arrays[out][r]) for out in target_outputs},
                actual={out: int(actual_nets[out][r]) for out in target_outputs},
            )
        )

    accuracy = round((passed_cases / n_rows) * 100.0, 2) if n_rows > 0 else 100.0
    return {
        "mode": mode,
        "passed": failed_cases == 0,
        "total_cases_checked": n_rows,
        "passed_cases": passed_cases,
        "failed_cases": failed_cases,
        "accuracy_pct": accuracy,
        "mismatches": mismatches,
        "summary": (
            f"All {n_rows} input combinations matched the {mode.replace('_', ' ')} specification."
            if failed_cases == 0
            else f"Verification failed on {failed_cases}/{n_rows} input combinations ({accuracy}% match)."
        ),
    }
