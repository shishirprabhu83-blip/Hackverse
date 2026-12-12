from __future__ import annotations

import re
from typing import Any, Dict, List

import numpy as np
import sympy as sp
from sympy.logic.boolalg import (
    And,
    Boolean,
    BooleanFalse,
    BooleanTrue,
    Equivalent,
    Implies,
    Nand,
    Nor,
    Not,
    Or,
    Xor,
)
from sympy.parsing.sympy_parser import parse_expr

from app.core.exceptions import LogicDetectiveError
from app.engine.validator import CompiledCircuit
from app.schemas.circuit import GateType


def circuit_to_sympy(compiled: CompiledCircuit) -> Dict[str, Boolean]:
    """Convert each circuit net and primary output into a SymPy Boolean expression."""
    net_exprs: Dict[str, Boolean] = {
        "0": sp.false,
        "1": sp.true,
    }
    for inp in compiled.inputs:
        net_exprs[inp] = sp.Symbol(inp, boolean=True)

    for gate in compiled.gates:
        args = [net_exprs[src] for src in gate.inputs]
        out_net = gate.effective_output()
        if gate.type == GateType.AND:
            expr = And(*args)
        elif gate.type == GateType.OR:
            expr = Or(*args)
        elif gate.type == GateType.NOT:
            expr = Not(args[0])
        elif gate.type == GateType.NAND:
            expr = Not(And(*args))
        elif gate.type == GateType.NOR:
            expr = Not(Or(*args))
        elif gate.type == GateType.XOR:
            expr = Xor(*args)
        elif gate.type == GateType.XNOR:
            expr = Not(Xor(*args))
        else:
            raise LogicDetectiveError(f"Unsupported gate type: {gate.type}")
        net_exprs[out_net] = expr

    return {out: net_exprs[out] for out in compiled.outputs}


def _preprocess_boolean_text(expr_str: str) -> str:
    """Convert common digital-logic keywords/operators into Python/SymPy infix/function syntax."""
    text = expr_str.strip()
    if not text:
        raise LogicDetectiveError("Boolean expression cannot be empty.")

    # Normalize common infix logical keywords outside identifiers
    # Support functional forms like NAND(A, B), NOR(A, B), XOR(A, B), XNOR(A, B), NOT(A), AND(A, B), OR(A, B)
    # and infix forms like A AND B, A OR B, NOT A, A XOR B, A XNOR B, A NAND B, A NOR B
    keyword_map = {
        "AND": "&",
        "OR": "|",
        "XOR": "^",
    }

    # Replace functional keywords first (case-insensitive)
    for fn_name in ("NAND", "NOR", "XNOR", "XOR", "AND", "OR", "NOT"):
        text = re.sub(
            rf"\b{fn_name}\s*\(",
            f"__{fn_name}__(",
            text,
            flags=re.IGNORECASE,
        )

    # Replace standalone infix keywords
    text = re.sub(r"\bNOT\b", "~", text, flags=re.IGNORECASE)
    for kw, op in keyword_map.items():
        text = re.sub(rf"\b{kw}\b", op, text, flags=re.IGNORECASE)

    # Restore functional calls to SymPy-friendly helpers
    text = text.replace("__NAND__(", "Nand(")
    text = text.replace("__NOR__(", "Nor(")
    text = text.replace("__XNOR__(", "Xnor(")
    text = text.replace("__XOR__(", "Xor(")
    text = text.replace("__AND__(", "And(")
    text = text.replace("__OR__(", "Or(")
    text = text.replace("__NOT__(", "Not(")
    text = text.replace("!", "~")
    return text


def _xnor_fn(*args: Boolean) -> Boolean:
    return Not(Xor(*args))


def parse_boolean_expression(expr_str: str, allowed_vars: List[str]) -> Boolean:
    """Safely parse a Boolean expression string against an explicit allowlist of symbols."""
    if len(expr_str) > 1000:
        raise LogicDetectiveError("Boolean expression exceeds maximum length of 1000 characters.")

    forbidden_substrings = ("**", "//", "<<", ">>", ".", "[", "]", "{", "}", ";", "=", "__")
    for bad in forbidden_substrings:
        if bad in expr_str:
            raise LogicDetectiveError(
                f"Disallowed token '{bad}' in Boolean expression: '{expr_str}'"
            )

    prepared = _preprocess_boolean_text(expr_str)

    # Validate that no unknown tokens or dunder attributes exist
    if "__" in prepared:
        raise LogicDetectiveError(
            f"Invalid characters or syntax in Boolean expression: '{expr_str}'"
        )

    local_dict: Dict[str, Any] = {
        "And": And,
        "Or": Or,
        "Not": Not,
        "Xor": Xor,
        "Nand": Nand,
        "Nor": Nor,
        "Xnor": _xnor_fn,
        "Implies": Implies,
        "Equivalent": Equivalent,
        "True": sp.true,
        "False": sp.false,
        "true": sp.true,
        "false": sp.false,
    }
    for var in allowed_vars:
        local_dict[var] = sp.Symbol(var, boolean=True)

    # Reject unknown identifiers before parsing
    tokens = re.findall(r"[A-Za-z_][A-Za-z0-9_]*", prepared)
    unknown = [t for t in tokens if t not in local_dict]
    if unknown:
        raise LogicDetectiveError(
            f"Unknown symbol(s) {unknown} in expression '{expr_str}'. Allowed inputs: {allowed_vars}."
        )

    try:
        parsed = parse_expr(prepared, local_dict=local_dict, global_dict={}, evaluate=True)
    except Exception as exc:
        raise LogicDetectiveError(
            f"Failed to parse Boolean expression '{expr_str}': {exc}"
        ) from exc

    if parsed == 1 or parsed is True:
        return sp.true
    if parsed == 0 or parsed is False:
        return sp.false
    if not isinstance(parsed, Boolean):
        raise LogicDetectiveError(
            f"Expression '{expr_str}' did not evaluate to a valid Boolean expression."
        )
    return parsed


def eval_sympy_numpy(
    expr: Boolean,
    input_names: List[str],
    input_matrix: np.ndarray,
) -> np.ndarray:
    """Evaluate a SymPy Boolean expression over a (M, K) uint8 NumPy input matrix."""
    n_rows = input_matrix.shape[0]
    col_map = {name: input_matrix[:, idx].astype(np.uint8) for idx, name in enumerate(input_names)}

    def _eval(node: Any) -> np.ndarray:
        if node is sp.true or node is True or node == 1:
            return np.ones(n_rows, dtype=np.uint8)
        if node is sp.false or node is False or node == 0:
            return np.zeros(n_rows, dtype=np.uint8)
        if isinstance(node, sp.Symbol):
            if node.name not in col_map:
                raise LogicDetectiveError(f"Missing input value for symbol '{node.name}'.")
            return col_map[node.name]
        if isinstance(node, Not):
            return (1 - _eval(node.args[0])).astype(np.uint8)
        if isinstance(node, And):
            acc = np.ones(n_rows, dtype=np.uint8)
            for arg in node.args:
                acc = np.bitwise_and(acc, _eval(arg))
            return acc
        if isinstance(node, Or):
            acc = np.zeros(n_rows, dtype=np.uint8)
            for arg in node.args:
                acc = np.bitwise_or(acc, _eval(arg))
            return acc
        if isinstance(node, Xor):
            acc = np.zeros(n_rows, dtype=np.uint8)
            for arg in node.args:
                acc = np.bitwise_xor(acc, _eval(arg))
            return acc
        if isinstance(node, Nand):
            acc = np.ones(n_rows, dtype=np.uint8)
            for arg in node.args:
                acc = np.bitwise_and(acc, _eval(arg))
            return (1 - acc).astype(np.uint8)
        if isinstance(node, Nor):
            acc = np.zeros(n_rows, dtype=np.uint8)
            for arg in node.args:
                acc = np.bitwise_or(acc, _eval(arg))
            return (1 - acc).astype(np.uint8)
        if isinstance(node, Implies):
            a = _eval(node.args[0])
            b = _eval(node.args[1])
            return np.bitwise_or(1 - a, b).astype(np.uint8)
        if isinstance(node, Equivalent):
            vals = [_eval(arg) for arg in node.args]
            acc = np.ones(n_rows, dtype=np.uint8)
            for v in vals[1:]:
                acc = np.bitwise_and(acc, (vals[0] == v).astype(np.uint8))
            return acc
        raise LogicDetectiveError(f"Unsupported Boolean AST node: {type(node).__name__}")

    return _eval(expr)


def count_literals(expr: Boolean) -> int:
    """Count total literal occurrences (symbols) in a SymPy Boolean expression."""
    if expr is sp.true or expr is sp.false:
        return 0
    if isinstance(expr, sp.Symbol):
        return 1
    if isinstance(expr, Not) and isinstance(expr.args[0], sp.Symbol):
        return 1
    return sum(count_literals(arg) for arg in getattr(expr, "args", ()))
