from __future__ import annotations

import shutil
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Set, Tuple

from app.eee.catalog import EEE_CATALOG_MAP
from app.schemas.eee import (
    EEECircuitDefinition,
    EEEComponentSpec,
    EEEValidationIssue,
    EEEValidationResponse,
    EEEWireSpec,
)

STANDALONE_BLOCK_TYPES = {
    "dc_motor",
    "dc_generator",
    "transformer_1ph",
    "transformer_3ph",
    "induction_motor_3ph",
    "induction_motor_1ph",
    "synchronous_motor",
    "synchronous_generator",
    "stepper_motor",
    "servo_motor",
    "bldc_motor",
    "buck_converter",
    "boost_converter",
    "buck_boost_converter",
    "dc_ac_inverter",
    "controlled_rectifier",
}

DIGITAL_ONLY_TYPES = {
    "logic_gate",
    "half_adder",
    "full_adder",
    "mux_2to1",
    "demux_1to2",
    "encoder_4to2",
    "decoder_2to4",
    "d_flipflop",
    "jk_flipflop",
    "sr_flipflop",
    "t_flipflop",
    "d_latch",
    "counter_4bit",
    "shift_register_4bit",
    "clock_generator",
    "digital_switch",
    "digital_led",
    "seven_segment",
    "ram_cell",
}


class _DisjointSet:
    def __init__(self) -> None:
        self.parent: Dict[str, str] = {}

    def find(self, x: str) -> str:
        if x not in self.parent:
            self.parent[x] = x
            return x
        while self.parent[x] != x:
            self.parent[x] = self.parent[self.parent[x]]
            x = self.parent[x]
        return x

    def union(self, a: str, b: str) -> None:
        ra, rb = self.find(a), self.find(b)
        if ra != rb:
            self.parent[rb] = ra


@dataclass
class CompiledElectricalNetlist:
    circuit: EEECircuitDefinition
    validation: EEEValidationResponse
    pin_node_map: Dict[str, str]  # "comp_id:pin_id" -> "0" | "N1" | ...
    non_ref_nodes: List[str]
    spice_netlist: str


def _pin_key(comp_id: str, pin_id: str) -> str:
    return f"{comp_id}:{pin_id}"


def _format_eng(val: float) -> str:
    if val == 0:
        return "0"
    av = abs(val)
    if av >= 1e6:
        return f"{val/1e6:g}Meg"
    if av >= 1e3:
        return f"{val/1e3:g}k"
    if av >= 1:
        return f"{val:g}"
    if av >= 1e-3:
        return f"{val*1e3:g}m"
    if av >= 1e-6:
        return f"{val*1e6:g}u"
    if av >= 1e-9:
        return f"{val*1e9:g}n"
    return f"{val:g}"


def _merged_params(comp: EEEComponentSpec) -> Dict[str, Any]:
    item = EEE_CATALOG_MAP.get(comp.type)
    defaults = dict(item.default_params) if item else {}
    defaults.update(comp.params or {})
    return defaults


def generate_spice_netlist(
    circuit: EEECircuitDefinition,
    pin_node_map: Dict[str, str],
) -> str:
    """Emit a standard SPICE deck representing the electrical MNA subcircuit."""
    lines: List[str] = ["* Logic Detective EEE Virtual Lab - Generated SPICE Netlist"]
    for idx, comp in enumerate(circuit.components, start=1):
        params = _merged_params(comp)
        cname = (comp.label or comp.id).replace(" ", "_")
        if comp.type == "ground":
            continue
        if comp.type == "resistor":
            n1 = pin_node_map.get(_pin_key(comp.id, "p"), "nc")
            n2 = pin_node_map.get(_pin_key(comp.id, "n"), "nc")
            lines.append(f"R_{cname} {n1} {n2} {_format_eng(float(params.get('resistance_ohm', 1000)))}")
        elif comp.type in ("capacitor", "polarized_capacitor"):
            n1 = pin_node_map.get(_pin_key(comp.id, "p"), "nc")
            n2 = pin_node_map.get(_pin_key(comp.id, "n"), "nc")
            lines.append(f"C_{cname} {n1} {n2} {_format_eng(float(params.get('capacitance_f', 1e-6)))}")
        elif comp.type == "inductor":
            n1 = pin_node_map.get(_pin_key(comp.id, "p"), "nc")
            n2 = pin_node_map.get(_pin_key(comp.id, "n"), "nc")
            lines.append(f"L_{cname} {n1} {n2} {_format_eng(float(params.get('inductance_h', 1e-3)))}")
        elif comp.type in ("dc_voltage", "battery"):
            n1 = pin_node_map.get(_pin_key(comp.id, "p"), "nc")
            n2 = pin_node_map.get(_pin_key(comp.id, "n"), "nc")
            lines.append(f"V_{cname} {n1} {n2} DC {float(params.get('voltage_v', 12.0)):g}")
        elif comp.type in ("ac_voltage", "sine_generator", "oscillator_wien"):
            n1 = pin_node_map.get(_pin_key(comp.id, "p"), "nc")
            n2 = pin_node_map.get(_pin_key(comp.id, "n"), "nc")
            voff = float(params.get("dc_offset_v", 0.0))
            vamp = float(params.get("amplitude_v", 5.0))
            freq = float(params.get("frequency_hz", 50.0))
            lines.append(f"V_{cname} {n1} {n2} SIN({voff:g} {vamp:g} {freq:g}) AC {vamp:g}")
        elif comp.type in ("dc_current", "ac_current"):
            n1 = pin_node_map.get(_pin_key(comp.id, "p"), "nc")
            n2 = pin_node_map.get(_pin_key(comp.id, "n"), "nc")
            cur = float(params.get("current_a", params.get("amplitude_a", 0.01)))
            lines.append(f"I_{cname} {n2} {n1} {cur:g}")
        elif comp.type in ("diode", "zener_diode", "schottky_diode", "led"):
            n1 = pin_node_map.get(_pin_key(comp.id, "p"), "nc")
            n2 = pin_node_map.get(_pin_key(comp.id, "n"), "nc")
            lines.append(f"D_{cname} {n1} {n2} MOD_{comp.type.upper()}")
        elif comp.type in ("npn_bjt", "pnp_bjt"):
            nc = pin_node_map.get(_pin_key(comp.id, "c"), "nc")
            nb = pin_node_map.get(_pin_key(comp.id, "b"), "nc")
            ne = pin_node_map.get(_pin_key(comp.id, "e"), "nc")
            lines.append(f"Q_{cname} {nc} {nb} {ne} MOD_{comp.type.upper()}")
        elif comp.type in ("nmos", "pmos"):
            nd = pin_node_map.get(_pin_key(comp.id, "d"), "nc")
            ng = pin_node_map.get(_pin_key(comp.id, "g"), "nc")
            ns = pin_node_map.get(_pin_key(comp.id, "s"), "nc")
            lines.append(f"M_{cname} {nd} {ng} {ns} {ns} MOD_{comp.type.upper()}")
        else:
            pins = EEE_CATALOG_MAP.get(comp.type).pins if comp.type in EEE_CATALOG_MAP else []
            p_nodes = " ".join(
                pin_node_map.get(_pin_key(comp.id, p.id), "nc") for p in pins
            )
            lines.append(f"* {cname} ({comp.type}) pins=[{p_nodes}] params={params}")

    s = circuit.sim_settings
    lines.append(".op")
    lines.append(f".ac dec {s.points_per_decade} {s.f_start_hz:g} {s.f_stop_hz:g}")
    lines.append(f".tran {s.t_step_s:g} {s.t_stop_s:g}")
    lines.append(".end")
    return "\n".join(lines)


def validate_and_compile_eee_circuit(
    circuit: EEECircuitDefinition,
) -> CompiledElectricalNetlist:
    """Validate structural topology, pins, ratings, short circuits, and build net map."""
    issues: List[EEEValidationIssue] = []
    comp_map: Dict[str, EEEComponentSpec] = {}

    if not circuit.components:
        issues.append(
            EEEValidationIssue(
                severity="error",
                code="EMPTY_CIRCUIT",
                message="The circuit workspace has no components.",
                suggestion="Drag sources, passive components, and a Ground terminal onto the canvas.",
            )
        )

    for comp in circuit.components:
        if comp.id in comp_map:
            issues.append(
                EEEValidationIssue(
                    severity="error",
                    code="DUPLICATE_COMPONENT_ID",
                    component_id=comp.id,
                    message=f"Duplicate component ID '{comp.id}'.",
                    suggestion="Ensure each component has a unique identifier.",
                )
            )
        comp_map[comp.id] = comp
        if comp.type not in EEE_CATALOG_MAP:
            issues.append(
                EEEValidationIssue(
                    severity="error",
                    code="UNKNOWN_COMPONENT",
                    component_id=comp.id,
                    message=f"Unknown component type '{comp.type}'.",
                    suggestion="Choose a supported component from the EEE catalog.",
                )
            )

    # Parameter validation
    for comp in circuit.components:
        params = _merged_params(comp)
        if comp.type in ("resistor", "potentiometer"):
            r = float(params.get("resistance_ohm", 0.0))
            if r <= 0:
                issues.append(
                    EEEValidationIssue(
                        severity="error",
                        code="INVALID_VALUE",
                        component_id=comp.id,
                        message=f"Component '{comp.label or comp.id}' has non-positive resistance ({r} Ω).",
                        suggestion="Set resistance > 0 Ω (e.g. 100 Ω or 1 kΩ).",
                    )
                )
        if comp.type in ("capacitor", "polarized_capacitor"):
            c = float(params.get("capacitance_f", 0.0))
            if c <= 0:
                issues.append(
                    EEEValidationIssue(
                        severity="error",
                        code="INVALID_VALUE",
                        component_id=comp.id,
                        message=f"Capacitor '{comp.label or comp.id}' has non-positive capacitance ({c} F).",
                        suggestion="Set capacitance > 0 F (e.g. 1e-6 for 1 µF).",
                    )
                )
        if comp.type == "inductor":
            ind = float(params.get("inductance_h", 0.0))
            if ind <= 0:
                issues.append(
                    EEEValidationIssue(
                        severity="error",
                        code="INVALID_VALUE",
                        component_id=comp.id,
                        message=f"Inductor '{comp.label or comp.id}' has non-positive inductance ({ind} H).",
                        suggestion="Set inductance > 0 H (e.g. 10e-3 for 10 mH).",
                    )
                )
        if comp.type in ("ac_voltage", "ac_current", "sine_generator", "square_generator", "triangle_generator", "pulse_generator", "function_generator", "pwm_controller"):
            freq = float(params.get("frequency_hz", 0.0))
            if freq <= 0:
                issues.append(
                    EEEValidationIssue(
                        severity="error",
                        code="INVALID_VALUE",
                        component_id=comp.id,
                        message=f"Source '{comp.label or comp.id}' has frequency <= 0 Hz.",
                        suggestion="Specify a positive frequency in Hz (e.g. 50 or 1000).",
                    )
                )

    # Disjoint set merges connected pins via wires and zero-ohm connectors
    dsu = _DisjointSet()
    pin_usage_count: Dict[str, int] = {}
    for comp in circuit.components:
        cat = EEE_CATALOG_MAP.get(comp.type)
        if not cat:
            continue
        for pin in cat.pins:
            k = _pin_key(comp.id, pin.id)
            dsu.find(k)
            pin_usage_count[k] = 0
        if comp.type == "connector":
            dsu.union(_pin_key(comp.id, "p"), _pin_key(comp.id, "n"))

    for wire in circuit.wires:
        if wire.source_component not in comp_map:
            issues.append(
                EEEValidationIssue(
                    severity="error",
                    code="DANGLING_WIRE",
                    message=f"Wire '{wire.id}' references missing source component '{wire.source_component}'.",
                    suggestion="Remove or reattach the dangling wire.",
                )
            )
            continue
        if wire.target_component not in comp_map:
            issues.append(
                EEEValidationIssue(
                    severity="error",
                    code="DANGLING_WIRE",
                    message=f"Wire '{wire.id}' references missing target component '{wire.target_component}'.",
                    suggestion="Remove or reattach the dangling wire.",
                )
            )
            continue

        src_cat = EEE_CATALOG_MAP.get(comp_map[wire.source_component].type)
        tgt_cat = EEE_CATALOG_MAP.get(comp_map[wire.target_component].type)
        if src_cat and not any(p.id == wire.source_pin for p in src_cat.pins):
            issues.append(
                EEEValidationIssue(
                    severity="error",
                    code="INVALID_PIN",
                    component_id=wire.source_component,
                    message=f"Invalid pin '{wire.source_pin}' on component '{wire.source_component}'.",
                    suggestion="Connect to a valid terminal pin on the component.",
                )
            )
            continue
        if tgt_cat and not any(p.id == wire.target_pin for p in tgt_cat.pins):
            issues.append(
                EEEValidationIssue(
                    severity="error",
                    code="INVALID_PIN",
                    component_id=wire.target_component,
                    message=f"Invalid pin '{wire.target_pin}' on component '{wire.target_component}'.",
                    suggestion="Connect to a valid terminal pin on the component.",
                )
            )
            continue

        sk = _pin_key(wire.source_component, wire.source_pin)
        tk = _pin_key(wire.target_component, wire.target_pin)
        dsu.union(sk, tk)
        pin_usage_count[sk] = pin_usage_count.get(sk, 0) + 1
        pin_usage_count[tk] = pin_usage_count.get(tk, 0) + 1

    # Identify ground roots
    ground_roots: Set[str] = set()
    for comp in circuit.components:
        if comp.type == "ground":
            ground_roots.add(dsu.find(_pin_key(comp.id, "gnd")))

    # Map DSU roots -> readable node names ("0" for GND, "N1", "N2", ... or custom wire net_name)
    root_to_name: Dict[str, str] = {}
    root_preferred_names: Dict[str, str] = {}
    for w in circuit.wires:
        if w.net_name and w.net_name.strip():
            sk = _pin_key(w.source_component, w.source_pin)
            root_preferred_names[dsu.find(sk)] = w.net_name.strip()

    node_idx = 1
    for root in list(ground_roots):
        root_to_name[root] = "0"

    for comp in circuit.components:
        cat = EEE_CATALOG_MAP.get(comp.type)
        if not cat:
            continue
        for pin in cat.pins:
            k = _pin_key(comp.id, pin.id)
            r = dsu.find(k)
            if r not in root_to_name:
                pref = root_preferred_names.get(r)
                if pref and pref != "0" and pref not in root_to_name.values():
                    root_to_name[r] = pref
                else:
                    root_to_name[r] = f"N{node_idx}"
                    node_idx += 1

    pin_node_map: Dict[str, str] = {
        k: root_to_name[dsu.find(k)] for k in pin_usage_count.keys()
    }

    non_ref_nodes = sorted({n for n in root_to_name.values() if n != "0"})

    # Check if circuit has electrical MNA components (beyond purely standalone machine/converter/digital blocks)
    electrical_comps = [
        c
        for c in circuit.components
        if c.type not in STANDALONE_BLOCK_TYPES
        and c.type not in DIGITAL_ONLY_TYPES
        and c.type != "ground"
    ]
    standalone_or_digital = [
        c
        for c in circuit.components
        if c.type in STANDALONE_BLOCK_TYPES or c.type in DIGITAL_ONLY_TYPES
    ]

    missing_ground = False
    if electrical_comps and not ground_roots:
        missing_ground = True
        issues.append(
            EEEValidationIssue(
                severity="error",
                code="MISSING_GROUND",
                message="No Ground (0V) reference terminal is connected in the electrical circuit.",
                suggestion="Place a Ground terminal (Category A -> Ground Reference) and wire it to your negative/reference rail.",
            )
        )

    # Check component connectivity (isolated/unconnected pins & open switches)
    floating_nodes: Set[str] = set()
    short_circuits: List[str] = []

    # Build electrical graph among component internal pin connections to trace reachability from GND
    adj_nodes: Dict[str, Set[str]] = {}
    for comp in circuit.components:
        cat = EEE_CATALOG_MAP.get(comp.type)
        if not cat:
            continue
        if comp.type in STANDALONE_BLOCK_TYPES or comp.type in DIGITAL_ONLY_TYPES or comp.type == "ground":
            continue
        params = _merged_params(comp)
        if comp.type == "switch_spst" and not params.get("closed", True):
            continue
        if comp.type == "push_button" and not params.get("pressed", True):
            continue
        if comp.type == "circuit_breaker" and not params.get("closed", True):
            continue
        if comp.type == "fuse" and params.get("blown", False):
            continue

        nodes_on_comp = [pin_node_map[_pin_key(comp.id, p.id)] for p in cat.pins]
        for a in nodes_on_comp:
            adj_nodes.setdefault(a, set()).update(nodes_on_comp)

    reachable_from_gnd: Set[str] = set()
    if "0" in root_to_name.values():
        stack = ["0"]
        while stack:
            cur = stack.pop()
            if cur in reachable_from_gnd:
                continue
            reachable_from_gnd.add(cur)
            for nxt in adj_nodes.get(cur, set()):
                if nxt not in reachable_from_gnd:
                    stack.append(nxt)

    # Detect unconnected terminals and floating islands for active electrical components
    ideal_voltage_pairs: Dict[Tuple[str, str], Tuple[str, float]] = {}
    for comp in circuit.components:
        cat = EEE_CATALOG_MAP.get(comp.type)
        if not cat or comp.type in STANDALONE_BLOCK_TYPES or comp.type in DIGITAL_ONLY_TYPES:
            continue
        if comp.type == "ground":
            if pin_usage_count.get(_pin_key(comp.id, "gnd"), 0) == 0 and electrical_comps:
                issues.append(
                    EEEValidationIssue(
                        severity="warning",
                        code="UNCONNECTED_GROUND",
                        component_id=comp.id,
                        message="Ground terminal is placed on the canvas but not wired to any component.",
                        suggestion="Connect the Ground terminal to your circuit reference node.",
                    )
                )
            continue

        params = _merged_params(comp)
        unwired_pins = [
            p.label
            for p in cat.pins
            if pin_usage_count.get(_pin_key(comp.id, p.id), 0) == 0
        ]
        # Skip optional/probe warnings for simple standalone meters if intentionally single-ended
        if unwired_pins:
            # Check if every pin is unwired
            if len(unwired_pins) == len(cat.pins):
                issues.append(
                    EEEValidationIssue(
                        severity="warning",
                        code="UNCONNECTED_COMPONENT",
                        component_id=comp.id,
                        message=f"Component '{comp.label or comp.id}' ({cat.name}) is completely unconnected.",
                        suggestion="Wire all required terminals into the closed loop or remove unused components.",
                    )
                )
            elif comp.type not in ("voltmeter", "digital_multimeter", "analog_multimeter", "oscilloscope"):
                issues.append(
                    EEEValidationIssue(
                        severity="error",
                        code="OPEN_CIRCUIT",
                        component_id=comp.id,
                        message=f"Open circuit on '{comp.label or comp.id}': terminal(s) {', '.join(unwired_pins)} are not connected.",
                        suggestion="Connect every active terminal to complete the current path.",
                    )
                )
            else:
                # 1 probe terminal left floating
                issues.append(
                    EEEValidationIssue(
                        severity="warning",
                        code="UNCONNECTED_PROBE",
                        component_id=comp.id,
                        message=f"Instrument '{comp.label or comp.id}' has unwired probe terminal(s): {', '.join(unwired_pins)}.",
                        suggestion="Wire the negative probe to GND (0V) or a reference node.",
                    )
                )

        # Short-circuit and semiconductor pin checks
        if comp.type in ("dc_voltage", "ac_voltage", "battery", "sine_generator", "square_generator", "pulse_generator", "triangle_generator", "function_generator", "oscillator_wien"):
            np = pin_node_map[_pin_key(comp.id, "p")]
            nn = pin_node_map[_pin_key(comp.id, "n")]
            r_int = float(params.get("internal_resistance_ohm", 0.0))
            if np == nn:
                msg = f"Short circuit: voltage source '{comp.label or comp.id}' '+' and '-' terminals are shorted to the same node ({np})."
                short_circuits.append(msg)
                issues.append(
                    EEEValidationIssue(
                        severity="error",
                        code="DIRECT_SHORT_CIRCUIT",
                        component_id=comp.id,
                        message=msg,
                        suggestion="Place a resistive/reactive load between '+' and '-' rather than shorting the source directly.",
                    )
                )
            elif r_int == 0.0:
                v_dc = float(params.get("voltage_v", params.get("dc_offset_v", 0.0)))
                pair = (min(np, nn), max(np, nn))
                signed_v = v_dc if np < nn else -v_dc
                if pair in ideal_voltage_pairs:
                    prev_id, prev_v = ideal_voltage_pairs[pair]
                    if abs(prev_v - signed_v) > 1e-6:
                        msg = f"KVL conflict (short circuit loop): ideal voltage sources '{prev_id}' and '{comp.id}' are wired in parallel with unequal voltages."
                        short_circuits.append(msg)
                        issues.append(
                            EEEValidationIssue(
                                severity="error",
                                code="PARALLEL_VOLTAGE_CONFLICT",
                                component_id=comp.id,
                                message=msg,
                                suggestion="Add series internal resistance (internal_resistance_ohm) or remove one conflicting ideal source.",
                            )
                        )
                else:
                    ideal_voltage_pairs[pair] = (comp.id, signed_v)

        if comp.type in ("npn_bjt", "pnp_bjt"):
            nb = pin_node_map[_pin_key(comp.id, "b")]
            nc = pin_node_map[_pin_key(comp.id, "c")]
            ne = pin_node_map[_pin_key(comp.id, "e")]
            if nb == nc == ne:
                issues.append(
                    EEEValidationIssue(
                        severity="error",
                        code="TRANSISTOR_SHORTED",
                        component_id=comp.id,
                        message=f"All three terminals (B, C, E) of transistor '{comp.label or comp.id}' are shorted together.",
                        suggestion="Separate Base, Collector, and Emitter nodes with appropriate biasing resistors.",
                    )
                )

        if comp.type in ("nmos", "pmos"):
            ng = pin_node_map[_pin_key(comp.id, "g")]
            nd = pin_node_map[_pin_key(comp.id, "d")]
            ns = pin_node_map[_pin_key(comp.id, "s")]
            if nd == ns:
                issues.append(
                    EEEValidationIssue(
                        severity="warning",
                        code="MOSFET_DS_SHORT",
                        component_id=comp.id,
                        message=f"MOSFET '{comp.label or comp.id}' Drain and Source are wired to the same node.",
                        suggestion="Connect Drain and Source across your switched/amplified load path.",
                    )
                )
            elif ng == ns:
                issues.append(
                    EEEValidationIssue(
                        severity="warning",
                        code="MOSFET_GS_SHORT",
                        component_id=comp.id,
                        message=f"MOSFET '{comp.label or comp.id}' Gate is tied directly to Source (Vgs = 0V; enhancement device will remain in cutoff).",
                        suggestion="Apply a gate bias voltage relative to Source if conduction is intended.",
                    )
                )

        if comp.type == "opamp":
            inp = pin_node_map[_pin_key(comp.id, "in_p")]
            inn = pin_node_map[_pin_key(comp.id, "in_n")]
            outn = pin_node_map[_pin_key(comp.id, "out")]
            if inp == inn:
                issues.append(
                    EEEValidationIssue(
                        severity="warning",
                        code="OPAMP_INPUTS_SHORTED",
                        component_id=comp.id,
                        message=f"Op-amp '{comp.label or comp.id}' '+' and '-' inputs are tied to the same node (differential input is forced to 0V).",
                        suggestion="Separate inverting and non-inverting inputs.",
                    )
                )
            if outn not in (pin_node_map.get(_pin_key(w_c, w_p), "") for w_c, w_p in []):
                pass

    # Record floating islands not reachable from ground
    if not missing_ground:
        for comp in electrical_comps:
            cat = EEE_CATALOG_MAP.get(comp.type)
            if not cat:
                continue
            for p in cat.pins:
                nname = pin_node_map[_pin_key(comp.id, p.id)]
                if nname != "0" and nname not in reachable_from_gnd:
                    floating_nodes.add(nname)

        if floating_nodes and electrical_comps:
            issues.append(
                EEEValidationIssue(
                    severity="warning",
                    code="FLOATING_NODE",
                    message=f"Floating node(s) detected without a DC path to Ground: {', '.join(sorted(floating_nodes))}.",
                    suggestion="Verify switches are closed and every subcircuit has a return path to Ground (0V).",
                )
            )

    if standalone_or_digital and not electrical_comps:
        issues.append(
            EEEValidationIssue(
                severity="info",
                code="MACROMODEL_MODE",
                message="Circuit uses behavioral/educational machine, power converter, or sequential macromodels.",
                suggestion="Run simulation to inspect steady-state, transient switching, or cycle-by-cycle responses.",
            )
        )

    has_error = any(i.severity == "error" for i in issues)
    spice_text = generate_spice_netlist(circuit, pin_node_map)

    val_resp = EEEValidationResponse(
        is_valid=not has_error,
        issues=issues,
        floating_nodes=sorted(floating_nodes),
        short_circuits=short_circuits,
        missing_ground=missing_ground,
        node_count=len(non_ref_nodes) + (1 if ground_roots else 0),
        net_map={k: v for k, v in root_to_name.items()},
        pin_node_map=pin_node_map,
        spice_netlist=spice_text,
        ngspice_available=shutil.which("ngspice") is not None,
    )
    return CompiledElectricalNetlist(
        circuit=circuit,
        validation=val_resp,
        pin_node_map=pin_node_map,
        non_ref_nodes=non_ref_nodes,
        spice_netlist=spice_text,
    )


def parse_spice_netlist(spice_text: str) -> EEECircuitDefinition:
    """Parse a standard basic SPICE .cir deck (R, C, L, V, I, D) into an EEECircuitDefinition."""
    components: List[EEEComponentSpec] = [
        EEEComponentSpec(id="gnd_0", type="ground", label="GND", position={"x": 80.0, "y": 320.0})
    ]
    # Track node -> list of (comp_id, pin_id) so we can synthesize point-to-point wires
    node_attachments: Dict[str, List[Tuple[str, str]]] = {"0": [("gnd_0", "gnd")]}

    def _parse_val(token: str) -> float:
        s = token.strip()
        mult = 1.0
        lower = s.lower()
        suffixes = [
            ("meg", 1e6),
            ("k", 1e3),
            ("m", 1e-3),
            ("u", 1e-6),
            ("n", 1e-9),
            ("p", 1e-12),
            ("f", 1e-15),
            ("g", 1e9),
        ]
        for suf, scale in suffixes:
            if lower.endswith(suf):
                s = s[: -len(suf)]
                mult = scale
                break
        try:
            return float(s) * mult
        except ValueError:
            return 1.0

    x_cursor = 140.0
    y_cursor = 120.0
    for idx, raw_line in enumerate(spice_text.splitlines()):
        line = raw_line.strip()
        if not line or line.startswith("*") or line.startswith("."):
            continue
        parts = line.split()
        if len(parts) < 3:
            continue
        name = parts[0]
        prefix = name[0].upper()
        n1, n2 = parts[1], parts[2]
        cid = f"spice_{name.lower()}"

        if prefix == "R" and len(parts) >= 4:
            comp = EEEComponentSpec(
                id=cid,
                type="resistor",
                label=name,
                position={"x": x_cursor, "y": y_cursor},
                params={"resistance_ohm": max(1e-3, _parse_val(parts[3]))},
            )
            components.append(comp)
            node_attachments.setdefault(n1, []).append((cid, "p"))
            node_attachments.setdefault(n2, []).append((cid, "n"))
        elif prefix == "C" and len(parts) >= 4:
            comp = EEEComponentSpec(
                id=cid,
                type="capacitor",
                label=name,
                position={"x": x_cursor, "y": y_cursor},
                params={"capacitance_f": max(1e-15, _parse_val(parts[3]))},
            )
            components.append(comp)
            node_attachments.setdefault(n1, []).append((cid, "p"))
            node_attachments.setdefault(n2, []).append((cid, "n"))
        elif prefix == "L" and len(parts) >= 4:
            comp = EEEComponentSpec(
                id=cid,
                type="inductor",
                label=name,
                position={"x": x_cursor, "y": y_cursor},
                params={"inductance_h": max(1e-12, _parse_val(parts[3]))},
            )
            components.append(comp)
            node_attachments.setdefault(n1, []).append((cid, "p"))
            node_attachments.setdefault(n2, []).append((cid, "n"))
        elif prefix == "V" and len(parts) >= 4:
            rest = " ".join(parts[3:])
            if "SIN(" in rest.upper():
                inner = rest[rest.find("(") + 1 : rest.find(")")].split() if "(" in rest and ")" in rest else []
                voff = _parse_val(inner[0]) if len(inner) > 0 else 0.0
                vamp = _parse_val(inner[1]) if len(inner) > 1 else 5.0
                freq = _parse_val(inner[2]) if len(inner) > 2 else 50.0
                comp = EEEComponentSpec(
                    id=cid,
                    type="ac_voltage",
                    label=name,
                    position={"x": x_cursor, "y": y_cursor},
                    params={"dc_offset_v": voff, "amplitude_v": vamp, "frequency_hz": freq},
                )
            else:
                val_tok = parts[4] if len(parts) >= 5 and parts[3].upper() == "DC" else parts[3]
                comp = EEEComponentSpec(
                    id=cid,
                    type="dc_voltage",
                    label=name,
                    position={"x": x_cursor, "y": y_cursor},
                    params={"voltage_v": _parse_val(val_tok)},
                )
            components.append(comp)
            node_attachments.setdefault(n1, []).append((cid, "p"))
            node_attachments.setdefault(n2, []).append((cid, "n"))
        elif prefix == "I" and len(parts) >= 4:
            comp = EEEComponentSpec(
                id=cid,
                type="dc_current",
                label=name,
                position={"x": x_cursor, "y": y_cursor},
                params={"current_a": _parse_val(parts[3])},
            )
            components.append(comp)
            # SPICE I n+ n- flows from n+ to n-, whereas our dc_current exits 'p'
            node_attachments.setdefault(n2, []).append((cid, "p"))
            node_attachments.setdefault(n1, []).append((cid, "n"))
        elif prefix == "D":
            comp = EEEComponentSpec(
                id=cid,
                type="diode",
                label=name,
                position={"x": x_cursor, "y": y_cursor},
            )
            components.append(comp)
            node_attachments.setdefault(n1, []).append((cid, "p"))
            node_attachments.setdefault(n2, []).append((cid, "n"))
        else:
            continue

        x_cursor += 170.0
        if x_cursor > 760.0:
            x_cursor = 140.0
            y_cursor += 150.0

    wires: List[EEEWireSpec] = []
    wire_counter = 1
    for net_name, pins in node_attachments.items():
        if len(pins) < 2:
            continue
        root_comp, root_pin = pins[0]
        for other_comp, other_pin in pins[1:]:
            wires.append(
                EEEWireSpec(
                    id=f"w_{wire_counter}",
                    source_component=root_comp,
                    source_pin=root_pin,
                    target_component=other_comp,
                    target_pin=other_pin,
                    net_name=net_name if net_name != "0" else "GND",
                )
            )
            wire_counter += 1

    return EEECircuitDefinition(components=components, wires=wires)
