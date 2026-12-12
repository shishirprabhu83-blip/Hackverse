from __future__ import annotations

from collections import defaultdict
from typing import Any, Dict, List, Optional

from app.engine.validator import CompiledCircuit
from app.schemas.analysis import CriticalPathNode
from app.schemas.circuit import GateType

# Estimated standard-cell intrinsic delays (ns) for combinational CMOS gates
INTRINSIC_GATE_DELAY_NS: Dict[GateType, float] = {
    GateType.NOT: 0.35,
    GateType.NAND: 0.45,
    GateType.NOR: 0.50,
    GateType.AND: 0.65,
    GateType.OR: 0.70,
    GateType.XOR: 1.05,
    GateType.XNOR: 1.10,
}

FANOUT_LOAD_DELAY_NS = 0.12
EXTRA_INPUT_PENALTY_NS = 0.08


def analyze_timing(compiled: CompiledCircuit) -> Dict[str, Any]:
    """Compute logic depth, fanout distribution, gate delays, and estimated critical path."""
    fanout_counts: Dict[str, int] = defaultdict(int)
    for gate in compiled.gates:
        for src in gate.inputs:
            if src not in ("0", "1"):
                fanout_counts[src] += 1
    for out in compiled.outputs:
        fanout_counts[out] += 1

    levels: Dict[str, int] = {"0": 0, "1": 0}
    arrival_ns: Dict[str, float] = {"0": 0.0, "1": 0.0}
    predecessor: Dict[str, Optional[str]] = {"0": None, "1": None}

    node_timings: List[CriticalPathNode] = []
    node_map: Dict[str, CriticalPathNode] = {}
    gate_type_dist: Dict[str, int] = defaultdict(int)
    level_width: Dict[int, int] = defaultdict(int)

    for inp in compiled.inputs:
        levels[inp] = 0
        arrival_ns[inp] = 0.0
        predecessor[inp] = None
        fo = fanout_counts.get(inp, 0)
        inp_node = CriticalPathNode(
            node_id=inp,
            node_type="PRIMARY_INPUT",
            level=0,
            intrinsic_delay_ns=0.0,
            fanout=fo,
            fanout_delay_ns=0.0,
            node_delay_ns=0.0,
            cumulative_arrival_ns=0.0,
        )
        node_map[inp] = inp_node

    for gate in compiled.gates:
        out_net = gate.effective_output()
        gate_type_dist[gate.type.value] += 1

        max_src_level = 0
        crit_src: Optional[str] = None
        max_src_arrival = -1.0

        for src in gate.inputs:
            src_lvl = levels.get(src, 0)
            if src_lvl > max_src_level:
                max_src_level = src_lvl
            src_arr = arrival_ns.get(src, 0.0)
            if src_arr > max_src_arrival:
                max_src_arrival = src_arr
                crit_src = src

        gate_level = max_src_level + 1
        level_width[gate_level] += 1
        levels[out_net] = gate_level

        base_delay = INTRINSIC_GATE_DELAY_NS[gate.type]
        extra_inputs = max(0, len(gate.inputs) - 2)
        intrinsic = round(base_delay + extra_inputs * EXTRA_INPUT_PENALTY_NS, 4)

        fo = fanout_counts.get(out_net, 0)
        fo_delay = round(max(0, fo - 1) * FANOUT_LOAD_DELAY_NS, 4)
        node_delay = round(intrinsic + fo_delay, 4)
        cum_arrival = round(max(0.0, max_src_arrival) + node_delay, 4)

        arrival_ns[out_net] = cum_arrival
        predecessor[out_net] = crit_src

        node_info = CriticalPathNode(
            node_id=gate.id,
            node_type=gate.type.value,
            level=gate_level,
            intrinsic_delay_ns=intrinsic,
            fanout=fo,
            fanout_delay_ns=fo_delay,
            node_delay_ns=node_delay,
            cumulative_arrival_ns=cum_arrival,
        )
        node_timings.append(node_info)
        node_map[out_net] = node_info

    # Trace critical path from the slowest primary output backwards
    logic_depth = max((levels.get(out, 0) for out in compiled.outputs), default=0)
    critical_out: Optional[str] = None
    max_out_delay = -1.0
    for out in compiled.outputs:
        d = arrival_ns.get(out, 0.0)
        if d > max_out_delay:
            max_out_delay = d
            critical_out = out

    critical_path: List[CriticalPathNode] = []
    curr = critical_out
    visited: set[str] = set()
    while curr is not None and curr not in visited:
        visited.add(curr)
        if curr in node_map:
            critical_path.append(node_map[curr])
        curr = predecessor.get(curr)
    critical_path.reverse()

    all_fanouts = [n.fanout for n in node_timings]
    max_fanout = max(all_fanouts, default=0)
    avg_fanout = round(sum(all_fanouts) / len(all_fanouts), 2) if all_fanouts else 0.0

    return {
        "gate_count": len(compiled.gates),
        "logic_depth": logic_depth,
        "estimated_critical_path_delay_ns": round(max(0.0, max_out_delay), 4),
        "critical_path": critical_path,
        "gate_type_distribution": dict(gate_type_dist),
        "level_width_distribution": dict(sorted(level_width.items())),
        "max_fanout": max_fanout,
        "average_fanout": avg_fanout,
        "node_timings": node_timings,
    }
