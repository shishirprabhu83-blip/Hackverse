from __future__ import annotations

from typing import Any, Dict, List, Optional, Set

import sympy as sp
from sympy.logic.boolalg import And, Boolean, Not, Or, Xor, simplify_logic
from sympy.logic.inference import satisfiable

from app.core.exceptions import LogicDetectiveError
from app.engine.sympy_utils import (
    circuit_to_sympy,
    count_literals,
    parse_boolean_expression,
)
from app.engine.validator import CompiledCircuit
from app.schemas.analysis import OutputSimplification
from app.schemas.simulation import OutputEquivalenceDetail


def _synthesize_netlist_from_expressions(
    input_names: List[str],
    simplified_exprs: Dict[str, Boolean],
) -> Dict[str, Any]:
    """Synthesize a clean combinational gate netlist (NOT/AND/OR) from simplified SymPy expressions."""
    gates: List[Dict[str, Any]] = []
    gate_counter = 1
    inv_cache: Dict[str, str] = {}
    used_nets: Set[str] = set(input_names) | set(simplified_exprs.keys()) | {"0", "1"}

    def _next_id(prefix: str = "SG") -> str:
        nonlocal gate_counter
        gid = f"{prefix}{gate_counter}"
        gate_counter += 1
        return gid

    def _fresh_net(base: str) -> str:
        candidate = base
        suffix = 1
        while candidate in used_nets:
            candidate = f"{base}_{suffix}"
            suffix += 1
        used_nets.add(candidate)
        return candidate

    def _emit_literal(node: Any) -> str:
        if isinstance(node, sp.Symbol):
            return node.name
        if isinstance(node, Not) and isinstance(node.args[0], sp.Symbol):
            var_name = node.args[0].name
            if var_name not in inv_cache:
                out_net = _fresh_net(f"__syn_inv_{var_name}")
                gates.append(
                    {
                        "id": _next_id(),
                        "type": "NOT",
                        "inputs": [var_name],
                        "output": out_net,
                    }
                )
                inv_cache[var_name] = out_net
            return inv_cache[var_name]
        return _emit_expr(node)

    def _emit_expr(node: Any, desired_output: Optional[str] = None) -> str:
        if node is sp.true:
            if desired_output:
                if input_names:
                    v = input_names[0]
                    inv_v = _emit_literal(Not(sp.Symbol(v, boolean=True)))
                    gates.append(
                        {
                            "id": _next_id(),
                            "type": "OR",
                            "inputs": [v, inv_v],
                            "output": desired_output,
                        }
                    )
                    return desired_output
            return "1"
        if node is sp.false:
            if desired_output:
                if input_names:
                    v = input_names[0]
                    inv_v = _emit_literal(Not(sp.Symbol(v, boolean=True)))
                    gates.append(
                        {
                            "id": _next_id(),
                            "type": "AND",
                            "inputs": [v, inv_v],
                            "output": desired_output,
                        }
                    )
                    return desired_output
            return "0"
        if isinstance(node, sp.Symbol):
            if desired_output and desired_output != node.name:
                gates.append(
                    {
                        "id": _next_id(),
                        "type": "OR",
                        "inputs": [node.name, node.name],
                        "output": desired_output,
                    }
                )
                return desired_output
            return node.name
        if isinstance(node, Not):
            inner_net = _emit_expr(node.args[0])
            out_net = desired_output or _fresh_net(f"__syn_n_{gate_counter}")
            gates.append(
                {
                    "id": _next_id(),
                    "type": "NOT",
                    "inputs": [inner_net],
                    "output": out_net,
                }
            )
            return out_net
        if isinstance(node, (And, Or, Xor)):
            gate_type = (
                "AND" if isinstance(node, And) else ("OR" if isinstance(node, Or) else "XOR")
            )
            child_nets = [_emit_literal(arg) for arg in node.args]
            out_net = desired_output or _fresh_net(f"__syn_n_{gate_counter}")
            gates.append(
                {
                    "id": _next_id(),
                    "type": gate_type,
                    "inputs": child_nets,
                    "output": out_net,
                }
            )
            return out_net
        raise LogicDetectiveError(
            f"Cannot synthesize gate for unsupported expression node '{type(node).__name__}'."
        )

    outputs: List[str] = []
    for out_name, expr in simplified_exprs.items():
        outputs.append(out_name)
        _emit_expr(expr, desired_output=out_name)

    return {
        "inputs": list(input_names),
        "outputs": outputs,
        "gates": gates,
    }


def simplify_circuit(
    compiled: CompiledCircuit,
    form: str = "dnf",
    synthesize_netlist: bool = True,
) -> Dict[str, Any]:
    """Simplify all output Boolean functions of a circuit using SymPy."""
    expr_map = circuit_to_sympy(compiled)

    outputs_summary: List[OutputSimplification] = []
    chosen_simplified: Dict[str, Boolean] = {}
    total_orig_literals = 0
    total_simp_literals = 0

    for out_name, orig_expr in expr_map.items():
        dnf_expr = simplify_logic(orig_expr, form="dnf", deep=True)
        cnf_expr = simplify_logic(orig_expr, form="cnf", deep=True)

        if form == "cnf":
            primary_expr = cnf_expr
        elif form == "dnf":
            primary_expr = dnf_expr
        else:
            primary_expr = (
                dnf_expr if count_literals(dnf_expr) <= count_literals(cnf_expr) else cnf_expr
            )

        chosen_simplified[out_name] = primary_expr
        orig_lit = count_literals(orig_expr)
        simp_lit = count_literals(primary_expr)
        total_orig_literals += orig_lit
        total_simp_literals += simp_lit

        reduction = (
            round(((orig_lit - simp_lit) / orig_lit) * 100.0, 2) if orig_lit > 0 else 0.0
        )
        outputs_summary.append(
            OutputSimplification(
                output_name=out_name,
                original_expression=str(orig_expr),
                simplified_dnf=str(dnf_expr),
                simplified_cnf=str(cnf_expr),
                original_literal_count=orig_lit,
                simplified_literal_count=simp_lit,
                literal_reduction_pct=reduction,
            )
        )

    overall_reduction = (
        round(((total_orig_literals - total_simp_literals) / total_orig_literals) * 100.0, 2)
        if total_orig_literals > 0
        else 0.0
    )

    simplified_netlist: Dict[str, Any] = {}
    simplified_gate_count = 0
    if synthesize_netlist:
        simplified_netlist = _synthesize_netlist_from_expressions(
            compiled.inputs, chosen_simplified
        )
        simplified_gate_count = len(simplified_netlist.get("gates", []))

    return {
        "outputs": outputs_summary,
        "total_original_literals": total_orig_literals,
        "total_simplified_literals": total_simp_literals,
        "overall_reduction_pct": overall_reduction,
        "simplified_circuit_json": simplified_netlist,
        "simplified_gate_count": simplified_gate_count,
    }


def check_equivalence(
    compiled_a: CompiledCircuit,
    compiled_b: Optional[CompiledCircuit] = None,
    target_expressions: Optional[Dict[str, str]] = None,
) -> Dict[str, Any]:
    """Formally check functional equivalence using SymPy SAT on Xor(A, B)."""
    if (compiled_b is None) == (target_expressions is None):
        raise LogicDetectiveError(
            "Provide either a target circuit or target expressions for equivalence checking."
        )

    exprs_a = circuit_to_sympy(compiled_a)

    if compiled_b is not None:
        if set(compiled_a.inputs) != set(compiled_b.inputs):
            raise LogicDetectiveError(
                f"Input mismatch between circuits: {compiled_a.inputs} vs {compiled_b.inputs}."
            )
        if set(compiled_a.outputs) != set(compiled_b.outputs):
            raise LogicDetectiveError(
                f"Output mismatch between circuits: {compiled_a.outputs} vs {compiled_b.outputs}."
            )
        exprs_b = circuit_to_sympy(compiled_b)
        all_inputs = compiled_a.inputs
        output_names = compiled_a.outputs
    else:
        assert target_expressions is not None
        missing = [o for o in target_expressions if o not in exprs_a]
        if missing:
            raise LogicDetectiveError(
                f"Target expressions reference outputs {missing} not present in circuit {compiled_a.outputs}."
            )
        exprs_b = {
            out: parse_boolean_expression(expr_str, compiled_a.inputs)
            for out, expr_str in target_expressions.items()
        }
        all_inputs = compiled_a.inputs
        output_names = list(target_expressions.keys())

    details: List[OutputEquivalenceDetail] = []
    all_equivalent = True

    for out_name in output_names:
        ea = exprs_a[out_name]
        eb = exprs_b[out_name]
        diff_expr = Xor(ea, eb)
        model = satisfiable(diff_expr)

        if model is False:
            details.append(
                OutputEquivalenceDetail(
                    output_name=out_name,
                    equivalent=True,
                )
            )
        else:
            all_equivalent = False
            counterexample: Dict[str, int] = {}
            sym_sub: Dict[sp.Symbol, Boolean] = {}
            for inp in all_inputs:
                sym = sp.Symbol(inp, boolean=True)
                bit = 1 if model.get(sym, False) else 0
                counterexample[inp] = bit
                sym_sub[sym] = sp.true if bit == 1 else sp.false

            val_a = 1 if bool(ea.subs(sym_sub)) else 0
            val_b = 1 if bool(eb.subs(sym_sub)) else 0
            details.append(
                OutputEquivalenceDetail(
                    output_name=out_name,
                    equivalent=False,
                    counterexample=counterexample,
                    actual_value_at_counterexample=val_a,
                    expected_value_at_counterexample=val_b,
                )
            )

    summary = (
        f"Circuits are formally equivalent across all {len(output_names)} output(s)."
        if all_equivalent
        else "Equivalence check failed: counterexample(s) found where outputs differ."
    )
    return {
        "equivalent": all_equivalent,
        "checked_outputs": details,
        "summary": summary,
    }
