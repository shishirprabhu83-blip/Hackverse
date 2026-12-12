from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from app.eee.catalog import EEE_CATALOG_MAP
from app.eee.validator import (
    DIGITAL_ONLY_TYPES,
    STANDALONE_BLOCK_TYPES,
    CompiledElectricalNetlist,
    _merged_params,
    _pin_key,
)
from app.schemas.eee import (
    EEEAcSweepResult,
    EEEAdvancedAnalysis,
    EEEComponentSpec,
    EEEComponentTelemetry,
    EEEDcOpResult,
    EEEDcSweepResult,
    EEETransientResult,
)

VT_THERMAL = 0.02585  # ~300K thermal voltage kT/q
KB_BOLTZMANN = 1.380649e-23
TEMP_KELVIN = 298.15
G_MIN = 1e-11


@dataclass
class _InternalElement:
    kind: str  # "R", "C", "L", "V", "I", "D", "ZENER", "Q", "M", "OPAMP", "VREG", "VCVS", "VCCS", "TF", "555"
    cid: str
    comp_type: str
    label: str
    nodes: Dict[str, str]
    params: Dict[str, Any] = field(default_factory=dict)
    owner_original: bool = True
    state: Dict[str, Any] = field(default_factory=dict)


def _node_idx(node_map: Dict[str, int], name: str) -> int:
    return node_map.get(name, -1)


def _add_g(mat: np.ndarray, i: int, j: int, g: float) -> None:
    if i >= 0:
        mat[i, i] += g
    if j >= 0:
        mat[j, j] += g
    if i >= 0 and j >= 0:
        mat[i, j] -= g
        mat[j, i] -= g


def _add_gm(mat: np.ndarray, out_p: int, out_n: int, in_p: int, in_n: int, gm: float) -> None:
    if out_p >= 0 and in_p >= 0:
        mat[out_p, in_p] += gm
    if out_p >= 0 and in_n >= 0:
        mat[out_p, in_n] -= gm
    if out_n >= 0 and in_p >= 0:
        mat[out_n, in_p] -= gm
    if out_n >= 0 and in_n >= 0:
        mat[out_n, in_n] += gm


def _add_rhs(vec: np.ndarray, p: int, n: int, cur_out_of_p: float) -> None:
    # Current entering node p from internal element n->p equals +cur_out_of_p
    if p >= 0:
        vec[p] += cur_out_of_p
    if n >= 0:
        vec[n] -= cur_out_of_p


def _eval_source_at_time(elem: _InternalElement, t: float) -> float:
    p = elem.params
    t_kind = elem.comp_type
    if t_kind in ("dc_voltage", "battery"):
        return float(p.get("voltage_v", 12.0))
    if t_kind in ("ac_voltage", "sine_generator", "oscillator_wien"):
        vamp = float(p.get("amplitude_v", 5.0))
        freq = float(p.get("frequency_hz", 50.0))
        phase = math.radians(float(p.get("phase_deg", 0.0)))
        voff = float(p.get("dc_offset_v", 0.0))
        return voff + vamp * math.sin(2.0 * math.pi * freq * t + phase)
    if t_kind in ("pulse_generator", "square_generator", "pwm_controller"):
        v_low = float(p.get("v_low_v", 0.0))
        v_high = float(p.get("v_high_v", 5.0))
        freq = max(1e-3, float(p.get("frequency_hz", 1000.0)))
        duty = max(1.0, min(99.0, float(p.get("duty_cycle_pct", 50.0)))) / 100.0
        period = 1.0 / freq
        frac = (t % period) / period
        return v_high if frac < duty else v_low
    if t_kind == "triangle_generator":
        v_low = float(p.get("v_low_v", -5.0))
        v_high = float(p.get("v_high_v", 5.0))
        freq = max(1e-3, float(p.get("frequency_hz", 1000.0)))
        frac = (t * freq) % 1.0
        tri = 2.0 * frac if frac < 0.5 else 2.0 * (1.0 - frac)
        return v_low + tri * (v_high - v_low)
    if t_kind == "function_generator":
        wf = str(p.get("waveform", "sine")).lower()
        vamp = float(p.get("amplitude_v", 5.0))
        freq = max(1e-3, float(p.get("frequency_hz", 1000.0)))
        voff = float(p.get("dc_offset_v", 0.0))
        duty = max(1.0, min(99.0, float(p.get("duty_cycle_pct", 50.0)))) / 100.0
        frac = (t * freq) % 1.0
        if wf == "square":
            return voff + (vamp if frac < duty else -vamp)
        if wf == "triangle":
            tri = 4.0 * frac - 1.0 if frac < 0.5 else 3.0 - 4.0 * frac
            return voff + vamp * tri
        if wf == "sawtooth":
            return voff + vamp * (2.0 * frac - 1.0)
        return voff + vamp * math.sin(2.0 * math.pi * freq * t)
    if t_kind == "dc_current":
        return float(p.get("current_a", 0.01))
    if t_kind == "ac_current":
        ia = float(p.get("amplitude_a", 0.01))
        freq = float(p.get("frequency_hz", 1000.0))
        phase = math.radians(float(p.get("phase_deg", 0.0)))
        ioff = float(p.get("dc_offset_a", 0.0))
        return ioff + ia * math.sin(2.0 * math.pi * freq * t + phase)
    return 0.0


def _eval_source_dc(elem: _InternalElement) -> float:
    p = elem.params
    if elem.comp_type in ("dc_voltage", "battery"):
        return float(p.get("voltage_v", 12.0))
    if elem.comp_type in ("ac_voltage", "sine_generator", "function_generator", "oscillator_wien"):
        return float(p.get("dc_offset_v", 0.0))
    if elem.comp_type in ("pulse_generator", "square_generator", "pwm_controller"):
        v_low = float(p.get("v_low_v", 0.0))
        v_high = float(p.get("v_high_v", 5.0))
        duty = max(0.0, min(100.0, float(p.get("duty_cycle_pct", 50.0)))) / 100.0
        return v_low + duty * (v_high - v_low)
    if elem.comp_type == "triangle_generator":
        return 0.5 * (float(p.get("v_low_v", -5.0)) + float(p.get("v_high_v", 5.0)))
    if elem.comp_type == "dc_current":
        return float(p.get("current_a", 0.01))
    if elem.comp_type == "ac_current":
        return float(p.get("dc_offset_a", 0.0))
    return 0.0


def _diode_iv(vd: float, params: Dict[str, Any], comp_type: str) -> Tuple[float, float]:
    """Clamped exponential Shockley diode + Zener breakdown with smooth derivative."""
    is_a = max(1e-22, float(params.get("is_a", 2e-6 if comp_type == "schottky_diode" else (1e-20 if comp_type == "led" else 1e-12))))
    n_id = max(0.8, float(params.get("n_ideality", 1.1 if comp_type == "schottky_diode" else 1.7)))
    nv = n_id * VT_THERMAL
    v_crit = nv * math.log(max(2.0, 0.5 / (is_a * nv)))
    v_crit = min(max(v_crit, 0.45), 2.8)

    if vd <= v_crit:
        exp_val = math.exp(max(-40.0, vd / nv))
        id_fwd = is_a * (exp_val - 1.0)
        gd_fwd = (is_a / nv) * exp_val
    else:
        exp_crit = math.exp(v_crit / nv)
        id_crit = is_a * (exp_crit - 1.0)
        gd_crit = (is_a / nv) * exp_crit
        id_fwd = id_crit + gd_crit * (vd - v_crit)
        gd_fwd = gd_crit

    # Photodiode reverse photocurrent
    if comp_type == "photodiode":
        irr = max(0.0, float(params.get("irradiance_w_m2", 500.0)))
        resp = max(0.0, float(params.get("responsivity_a_w", 0.4)))
        area_m2 = max(1e-8, float(params.get("area_cm2", 0.1)) * 1e-4)
        i_photo = irr * resp * area_m2
        id_fwd -= i_photo

    # Reverse breakdown for Zener diode
    if comp_type == "zener_diode":
        vz = abs(float(params.get("vz_v", 5.1)))
        rz = max(0.5, float(params.get("r_z_ohm", 5.0)))
        v_rev = -vd - vz
        if v_rev > -0.2:
            k_z = 20.0
            if v_rev < 0.35:
                ez = math.exp(k_z * v_rev)
                iz = 1e-4 * ez
                gz = 1e-4 * k_z * ez
            else:
                e0 = math.exp(k_z * 0.35)
                iz = 1e-4 * e0 + (v_rev - 0.35) / rz
                gz = 1.0 / rz
            id_fwd -= iz
            gd_fwd += gz

    return id_fwd, max(G_MIN, gd_fwd + G_MIN)


def _expand_circuit_to_elements(
    compiled: CompiledElectricalNetlist,
    relay_closed_map: Optional[Dict[str, bool]] = None,
) -> Tuple[List[_InternalElement], List[str], Dict[str, str]]:
    """Expand component specs (including composite blocks) into MNA primitives."""
    circuit = compiled.circuit
    pnm = compiled.pin_node_map
    elements: List[_InternalElement] = []
    extra_nodes: List[str] = []

    def pin_node(cid: str, pid: str) -> str:
        return pnm.get(_pin_key(cid, pid), "0")

    def add_internal_node(suffix: str) -> str:
        nname = f"_int_{suffix}"
        if nname not in extra_nodes:
            extra_nodes.append(nname)
        return nname

    for comp in circuit.components:
        if comp.type in STANDALONE_BLOCK_TYPES or comp.type in DIGITAL_ONLY_TYPES or comp.type in ("ground", "connector"):
            continue
        params = _merged_params(comp)
        lbl = comp.label or comp.id

        if comp.type == "resistor":
            elements.append(_InternalElement("R", comp.id, comp.type, lbl, {"p": pin_node(comp.id, "p"), "n": pin_node(comp.id, "n")}, params))
        elif comp.type == "potentiometer":
            rtot = max(1e-2, float(params.get("resistance_ohm", 10000.0)))
            alpha = max(0.01, min(0.99, float(params.get("wiper_pct", 50.0)) / 100.0))
            na, nw, nb = pin_node(comp.id, "a"), pin_node(comp.id, "w"), pin_node(comp.id, "b")
            elements.append(_InternalElement("R", f"{comp.id}_top", "resistor", f"{lbl}_top", {"p": na, "n": nw}, {"resistance_ohm": rtot * (1.0 - alpha)}, owner_original=False))
            elements.append(_InternalElement("R", f"{comp.id}_bot", "resistor", f"{lbl}_bot", {"p": nw, "n": nb}, {"resistance_ohm": rtot * alpha}, owner_original=False))
            # Keep owner stub for reporting
            elements.append(_InternalElement("POT_META", comp.id, comp.type, lbl, {"a": na, "w": nw, "b": nb}, params))
        elif comp.type in ("capacitor", "polarized_capacitor"):
            elements.append(_InternalElement("C", comp.id, comp.type, lbl, {"p": pin_node(comp.id, "p"), "n": pin_node(comp.id, "n")}, params))
        elif comp.type == "inductor":
            elements.append(_InternalElement("L", comp.id, comp.type, lbl, {"p": pin_node(comp.id, "p"), "n": pin_node(comp.id, "n")}, params))
        elif comp.type == "transformer":
            elements.append(_InternalElement("TF", comp.id, comp.type, lbl, {
                "pri_p": pin_node(comp.id, "pri_p"),
                "pri_n": pin_node(comp.id, "pri_n"),
                "sec_p": pin_node(comp.id, "sec_p"),
                "sec_n": pin_node(comp.id, "sec_n"),
            }, params))
        elif comp.type in ("switch_spst", "push_button", "fuse", "circuit_breaker"):
            is_closed = True
            if comp.type == "switch_spst":
                is_closed = bool(params.get("closed", True))
            elif comp.type == "push_button":
                is_closed = bool(params.get("pressed", True))
            elif comp.type == "circuit_breaker":
                is_closed = bool(params.get("closed", True))
            elif comp.type == "fuse":
                is_closed = not bool(params.get("blown", False))
            r_eff = float(params.get("r_on_ohm", params.get("r_ohm", 0.01))) if is_closed else 1e10
            elements.append(_InternalElement("R", comp.id, comp.type, lbl, {"p": pin_node(comp.id, "p"), "n": pin_node(comp.id, "n")}, {"resistance_ohm": r_eff, **params}))
        elif comp.type == "relay":
            cp, cn = pin_node(comp.id, "coil_p"), pin_node(comp.id, "coil_n")
            com, no = pin_node(comp.id, "com"), pin_node(comp.id, "no")
            elements.append(_InternalElement("R", f"{comp.id}_coil", comp.type, lbl, {"p": cp, "n": cn}, {"resistance_ohm": float(params.get("coil_r_ohm", 120.0)), **params}))
            closed = relay_closed_map.get(comp.id, False) if relay_closed_map else False
            elements.append(_InternalElement("R", f"{comp.id}_contact", "relay_contact", f"{lbl}_contact", {"p": com, "n": no}, {"resistance_ohm": 0.02 if closed else 1e10}, owner_original=False))
        elif comp.type in ("dc_voltage", "ac_voltage", "battery", "pulse_generator", "sine_generator", "square_generator", "triangle_generator", "function_generator", "oscillator_wien", "pwm_controller"):
            elements.append(_InternalElement("V", comp.id, comp.type, lbl, {"p": pin_node(comp.id, "p"), "n": pin_node(comp.id, "n")}, params))
        elif comp.type in ("dc_current", "ac_current"):
            elements.append(_InternalElement("I", comp.id, comp.type, lbl, {"p": pin_node(comp.id, "p"), "n": pin_node(comp.id, "n")}, params))
        elif comp.type == "vcvs":
            elements.append(_InternalElement("VCVS", comp.id, comp.type, lbl, {
                "out_p": pin_node(comp.id, "out_p"),
                "out_n": pin_node(comp.id, "out_n"),
                "ctrl_p": pin_node(comp.id, "ctrl_p"),
                "ctrl_n": pin_node(comp.id, "ctrl_n"),
            }, params))
        elif comp.type == "vccs":
            elements.append(_InternalElement("VCCS", comp.id, comp.type, lbl, {
                "out_p": pin_node(comp.id, "out_p"),
                "out_n": pin_node(comp.id, "out_n"),
                "ctrl_p": pin_node(comp.id, "ctrl_p"),
                "ctrl_n": pin_node(comp.id, "ctrl_n"),
            }, params))
        elif comp.type in ("diode", "zener_diode", "schottky_diode", "led", "photodiode"):
            elements.append(_InternalElement("D", comp.id, comp.type, lbl, {"p": pin_node(comp.id, "p"), "n": pin_node(comp.id, "n")}, params))
        elif comp.type == "bridge_rectifier":
            ac1, ac2 = pin_node(comp.id, "ac1"), pin_node(comp.id, "ac2")
            dp, dn = pin_node(comp.id, "dc_pos"), pin_node(comp.id, "dc_neg")
            d_params = {"is_a": float(params.get("is_a", 1e-11)), "n_ideality": float(params.get("n_ideality", 1.8))}
            elements.append(_InternalElement("D", f"{comp.id}_d1", "diode", f"{lbl}_D1", {"p": ac1, "n": dp}, d_params, owner_original=False))
            elements.append(_InternalElement("D", f"{comp.id}_d2", "diode", f"{lbl}_D2", {"p": ac2, "n": dp}, d_params, owner_original=False))
            elements.append(_InternalElement("D", f"{comp.id}_d3", "diode", f"{lbl}_D3", {"p": dn, "n": ac1}, d_params, owner_original=False))
            elements.append(_InternalElement("D", f"{comp.id}_d4", "diode", f"{lbl}_D4", {"p": dn, "n": ac2}, d_params, owner_original=False))
            elements.append(_InternalElement("BRIDGE_META", comp.id, comp.type, lbl, {"ac1": ac1, "ac2": ac2, "dc_pos": dp, "dc_neg": dn}, params))
        elif comp.type in ("npn_bjt", "pnp_bjt"):
            elements.append(_InternalElement("Q", comp.id, comp.type, lbl, {
                "b": pin_node(comp.id, "b"),
                "c": pin_node(comp.id, "c"),
                "e": pin_node(comp.id, "e"),
            }, params))
        elif comp.type in ("nmos", "pmos", "njfet"):
            elements.append(_InternalElement("M", comp.id, comp.type, lbl, {
                "g": pin_node(comp.id, "g"),
                "d": pin_node(comp.id, "d"),
                "s": pin_node(comp.id, "s"),
            }, params))
        elif comp.type == "igbt":
            elements.append(_InternalElement("IGBT", comp.id, comp.type, lbl, {
                "g": pin_node(comp.id, "g"),
                "c": pin_node(comp.id, "c"),
                "e": pin_node(comp.id, "e"),
            }, params))
        elif comp.type in ("opamp", "comparator"):
            elements.append(_InternalElement("OPAMP", comp.id, comp.type, lbl, {
                "in_p": pin_node(comp.id, "in_p"),
                "in_n": pin_node(comp.id, "in_n"),
                "out": pin_node(comp.id, "out"),
            }, params))
        elif comp.type == "differential_amp":
            v_gain = float(params.get("gain", 5.0))
            v_rail = float(params.get("v_rail_v", 15.0))
            elements.append(_InternalElement("OPAMP", comp.id, "differential_amp", lbl, {
                "in_p": pin_node(comp.id, "in_p"),
                "in_n": pin_node(comp.id, "in_n"),
                "out": pin_node(comp.id, "out"),
            }, {"gain_ol": v_gain, "closed_loop": True, "v_rail_v": v_rail, "r_in_ohm": 1e6, "r_out_ohm": 25.0}))
        elif comp.type == "instrumentation_amp":
            v_gain = float(params.get("gain", 10.0))
            v_rail = float(params.get("v_rail_v", 15.0))
            elements.append(_InternalElement("OPAMP", comp.id, "instrumentation_amp", lbl, {
                "in_p": pin_node(comp.id, "in_p"),
                "in_n": pin_node(comp.id, "in_n"),
                "out": pin_node(comp.id, "out"),
                "ref": pin_node(comp.id, "ref"),
            }, {"gain_ol": v_gain, "closed_loop": True, "v_rail_v": v_rail, "r_in_ohm": 1e7, "r_out_ohm": 20.0}))
        elif comp.type == "inverting_amp":
            nin = pin_node(comp.id, "in")
            ngnd = pin_node(comp.id, "gnd")
            nout = pin_node(comp.id, "out")
            nsum = add_internal_node(f"{comp.id}_sum")
            rin = max(1.0, float(params.get("rin_ohm", 1000.0)))
            rf = max(1.0, float(params.get("rf_ohm", 10000.0)))
            elements.append(_InternalElement("R", f"{comp.id}_rin", "resistor", f"{lbl}_Rin", {"p": nin, "n": nsum}, {"resistance_ohm": rin}, owner_original=False))
            elements.append(_InternalElement("R", f"{comp.id}_rf", "resistor", f"{lbl}_Rf", {"p": nsum, "n": nout}, {"resistance_ohm": rf}, owner_original=False))
            elements.append(_InternalElement("OPAMP", comp.id, "opamp", lbl, {"in_p": ngnd, "in_n": nsum, "out": nout}, {"gain_ol": 100000.0, "v_rail_v": float(params.get("v_rail_v", 15.0)), "r_in_ohm": 2e6, "r_out_ohm": 25.0}))
        elif comp.type == "non_inverting_amp":
            nin = pin_node(comp.id, "in")
            ngnd = pin_node(comp.id, "gnd")
            nout = pin_node(comp.id, "out")
            nfb = add_internal_node(f"{comp.id}_fb")
            rg = max(1.0, float(params.get("rg_ohm", 1000.0)))
            rf = max(1.0, float(params.get("rf_ohm", 9000.0)))
            elements.append(_InternalElement("R", f"{comp.id}_rg", "resistor", f"{lbl}_Rg", {"p": nfb, "n": ngnd}, {"resistance_ohm": rg}, owner_original=False))
            elements.append(_InternalElement("R", f"{comp.id}_rf", "resistor", f"{lbl}_Rf", {"p": nout, "n": nfb}, {"resistance_ohm": rf}, owner_original=False))
            elements.append(_InternalElement("OPAMP", comp.id, "opamp", lbl, {"in_p": nin, "in_n": nfb, "out": nout}, {"gain_ol": 100000.0, "v_rail_v": float(params.get("v_rail_v", 15.0)), "r_in_ohm": 2e6, "r_out_ohm": 25.0}))
        elif comp.type == "passive_filter":
            nin = pin_node(comp.id, "in")
            ngnd = pin_node(comp.id, "gnd")
            nout = pin_node(comp.id, "out")
            r_val = max(1.0, float(params.get("r_ohm", 1000.0)))
            c_val = max(1e-12, float(params.get("c_f", 159.15e-9)))
            elements.append(_InternalElement("R", f"{comp.id}_r", "resistor", f"{lbl}_R", {"p": nin, "n": nout}, {"resistance_ohm": r_val}, owner_original=False))
            elements.append(_InternalElement("C", f"{comp.id}_c", "capacitor", f"{lbl}_C", {"p": nout, "n": ngnd}, {"capacitance_f": c_val}, owner_original=False))
            elements.append(_InternalElement("FILTER_META", comp.id, comp.type, lbl, {"in": nin, "gnd": ngnd, "out": nout}, params))
        elif comp.type == "active_filter":
            # 2nd-order Sallen-Key unity-gain low pass
            nin = pin_node(comp.id, "in")
            ngnd = pin_node(comp.id, "gnd")
            nout = pin_node(comp.id, "out")
            n1 = add_internal_node(f"{comp.id}_n1")
            n2 = add_internal_node(f"{comp.id}_n2")
            r_val = max(1.0, float(params.get("r_ohm", 1590.0)))
            c_val = max(1e-12, float(params.get("c_f", 100e-9)))
            elements.append(_InternalElement("R", f"{comp.id}_r1", "resistor", f"{lbl}_R1", {"p": nin, "n": n1}, {"resistance_ohm": r_val}, owner_original=False))
            elements.append(_InternalElement("R", f"{comp.id}_r2", "resistor", f"{lbl}_R2", {"p": n1, "n": n2}, {"resistance_ohm": r_val}, owner_original=False))
            elements.append(_InternalElement("C", f"{comp.id}_c1", "capacitor", f"{lbl}_C1", {"p": n1, "n": nout}, {"capacitance_f": c_val * 2.0}, owner_original=False))
            elements.append(_InternalElement("C", f"{comp.id}_c2", "capacitor", f"{lbl}_C2", {"p": n2, "n": ngnd}, {"capacitance_f": c_val * 0.5}, owner_original=False))
            elements.append(_InternalElement("OPAMP", comp.id, "opamp", lbl, {"in_p": n2, "in_n": nout, "out": nout}, {"gain_ol": 100000.0, "v_rail_v": 15.0, "r_in_ohm": 2e6, "r_out_ohm": 20.0}))
        elif comp.type == "wave_shaper":
            nin = pin_node(comp.id, "in")
            ngnd = pin_node(comp.id, "gnd")
            nout = pin_node(comp.id, "out")
            elements.append(_InternalElement("R", f"{comp.id}_rs", "resistor", f"{lbl}_Rs", {"p": nin, "n": nout}, {"resistance_ohm": float(params.get("r_series_ohm", 100.0))}, owner_original=False))
            elements.append(_InternalElement("D", f"{comp.id}_z1", "zener_diode", f"{lbl}_Zpos", {"p": ngnd, "n": nout}, {"vz_v": abs(float(params.get("clip_pos_v", 3.3)))}, owner_original=False))
            elements.append(_InternalElement("D", f"{comp.id}_z2", "zener_diode", f"{lbl}_Zneg", {"p": nout, "n": ngnd}, {"vz_v": abs(float(params.get("clip_neg_v", -3.3)))}, owner_original=False))
            elements.append(_InternalElement("SHAPER_META", comp.id, comp.type, lbl, {"in": nin, "gnd": ngnd, "out": nout}, params))
        elif comp.type == "voltage_regulator":
            elements.append(_InternalElement("VREG", comp.id, comp.type, lbl, {
                "in": pin_node(comp.id, "in"),
                "gnd": pin_node(comp.id, "gnd"),
                "out": pin_node(comp.id, "out"),
            }, params))
        elif comp.type == "timer_555":
            elements.append(_InternalElement("555", comp.id, comp.type, lbl, {
                "gnd": pin_node(comp.id, "gnd"),
                "trig": pin_node(comp.id, "trig"),
                "out": pin_node(comp.id, "out"),
                "thresh": pin_node(comp.id, "thresh"),
                "disch": pin_node(comp.id, "disch"),
                "vcc": pin_node(comp.id, "vcc"),
            }, params, state={"high": True}))
        elif comp.type in ("voltmeter", "digital_multimeter", "analog_multimeter", "frequency_counter", "lcr_meter", "power_factor_meter", "ohmmeter"):
            elements.append(_InternalElement("R", comp.id, comp.type, lbl, {"p": pin_node(comp.id, "p"), "n": pin_node(comp.id, "n")}, {"resistance_ohm": 1e7, **params}))
        elif comp.type == "ammeter":
            elements.append(_InternalElement("V", comp.id, comp.type, lbl, {"p": pin_node(comp.id, "p"), "n": pin_node(comp.id, "n")}, {"voltage_v": 0.0, "internal_resistance_ohm": 0.001}))
        elif comp.type == "wattmeter":
            elements.append(_InternalElement("V", f"{comp.id}_i", comp.type, lbl, {"p": pin_node(comp.id, "i_in"), "n": pin_node(comp.id, "i_out")}, {"voltage_v": 0.0, "internal_resistance_ohm": 0.001}))
            elements.append(_InternalElement("R", f"{comp.id}_v", "wattmeter_vsense", lbl, {"p": pin_node(comp.id, "v_p"), "n": pin_node(comp.id, "v_n")}, {"resistance_ohm": 1e7}, owner_original=False))
        elif comp.type == "energy_meter":
            elements.append(_InternalElement("R", comp.id, comp.type, lbl, {"p": pin_node(comp.id, "v_p"), "n": pin_node(comp.id, "v_n")}, {"resistance_ohm": 1e7, **params}))
        elif comp.type == "oscilloscope":
            g = pin_node(comp.id, "gnd")
            elements.append(_InternalElement("R", f"{comp.id}_ch1", comp.type, lbl, {"p": pin_node(comp.id, "ch1"), "n": g}, {"resistance_ohm": 1e7, **params}))
            elements.append(_InternalElement("R", f"{comp.id}_ch2", "oscilloscope_ch2", lbl, {"p": pin_node(comp.id, "ch2"), "n": g}, {"resistance_ohm": 1e7}, owner_original=False))

    all_nodes = sorted((set(compiled.non_ref_nodes) | set(extra_nodes)) - {"0"})
    node_index = {n: i for i, n in enumerate(all_nodes)}
    return elements, all_nodes, {"zero_ref": "0"} if "0" else {}


def _solve_linear_system(A: np.ndarray, z: np.ndarray) -> Tuple[np.ndarray, bool]:
    """Solve Ax = z with gentle diagonal regularization if a floating node causes singularity."""
    n = A.shape[0]
    if n == 0:
        return np.zeros(0, dtype=float), True
    try:
        x = np.linalg.solve(A, z)
        return x, True
    except np.linalg.LinAlgError:
        reg = np.eye(n, dtype=float) * 1e-8
        try:
            x = np.linalg.solve(A + reg, z)
            return x, True
        except np.linalg.LinAlgError:
            x, *_ = np.linalg.lstsq(A + reg, z, rcond=None)
            return x, False


def _solve_operating_state(
    elements: List[_InternalElement],
    non_ref_nodes: List[str],
    *,
    is_transient: bool = False,
    t: float = 0.0,
    dt: float = 1e-4,
    use_trapezoidal: bool = False,
    prev_cap_v: Optional[Dict[str, float]] = None,
    prev_cap_i: Optional[Dict[str, float]] = None,
    prev_ind_i: Optional[Dict[str, float]] = None,
    prev_ind_v: Optional[Dict[str, float]] = None,
    x_init: Optional[np.ndarray] = None,
    override_params: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Tuple[np.ndarray, Dict[str, int], Dict[str, int], bool, int]:
    """Core Newton-Raphson MNA solver used by DC OP, DC Sweep, and Transient timesteps."""
    n_nodes = len(non_ref_nodes)
    node_idx = {name: i for i, name in enumerate(non_ref_nodes)}

    # Allocate MNA branch current unknowns for V sources, L (in DC or Transient), VCVS, TF
    branch_map: Dict[str, int] = {}
    b_cursor = n_nodes
    for el in elements:
        if el.kind in ("V", "VCVS", "L", "TF"):
            branch_map[el.cid] = b_cursor
            b_cursor += 1
    dim = b_cursor

    if dim == 0:
        return np.zeros(0, dtype=float), node_idx, branch_map, True, 0

    x = np.zeros(dim, dtype=float) if x_init is None or len(x_init) != dim else x_init.copy()

    def _v(nname: str, vec: np.ndarray) -> float:
        idx = _node_idx(node_idx, nname)
        return float(vec[idx]) if idx >= 0 else 0.0

    def _params_for(el: _InternalElement) -> Dict[str, Any]:
        if override_params and el.cid in override_params:
            merged = dict(el.params)
            merged.update(override_params[el.cid])
            return merged
        return el.params

    has_nonlinear = any(el.kind in ("D", "Q", "M", "IGBT", "OPAMP", "VREG", "555") for el in elements)
    max_iters = 70 if has_nonlinear else 1
    converged = True
    iters_used = 0

    for it in range(1, max_iters + 1):
        iters_used = it
        A = np.zeros((dim, dim), dtype=float)
        z = np.zeros(dim, dtype=float)

        # Tiny global gmin stabilization on every non-ref node prevents singular matrices
        for ni in range(n_nodes):
            A[ni, ni] += G_MIN

        for el in elements:
            p = _params_for(el)
            if el.kind == "R":
                r = max(1e-4, float(p.get("resistance_ohm", 1000.0)))
                g = 1.0 / r
                _add_g(A, _node_idx(node_idx, el.nodes["p"]), _node_idx(node_idx, el.nodes["n"]), g)

            elif el.kind == "C":
                np_i = _node_idx(node_idx, el.nodes["p"])
                nn_i = _node_idx(node_idx, el.nodes["n"])
                if not is_transient:
                    _add_g(A, np_i, nn_i, G_MIN)
                else:
                    c_val = max(1e-15, float(p.get("capacitance_f", 1e-6)))
                    v_prev = prev_cap_v.get(el.cid, 0.0) if prev_cap_v else 0.0
                    i_prev = prev_cap_i.get(el.cid, 0.0) if prev_cap_i else 0.0
                    if use_trapezoidal:
                        g_eq = (2.0 * c_val) / dt
                        i_hist = g_eq * v_prev + i_prev
                    else:
                        g_eq = c_val / dt
                        i_hist = g_eq * v_prev
                    _add_g(A, np_i, nn_i, g_eq)
                    _add_rhs(z, np_i, nn_i, i_hist)

            elif el.kind == "L":
                np_i = _node_idx(node_idx, el.nodes["p"])
                nn_i = _node_idx(node_idx, el.nodes["n"])
                br = branch_map[el.cid]
                rw = max(1e-4, float(p.get("r_dc_ohm", 0.2)))
                if np_i >= 0:
                    A[np_i, br] += 1.0
                    A[br, np_i] += 1.0
                if nn_i >= 0:
                    A[nn_i, br] -= 1.0
                    A[br, nn_i] -= 1.0
                if not is_transient:
                    A[br, br] -= rw
                else:
                    ind = max(1e-12, float(p.get("inductance_h", 1e-3)))
                    i_prev = prev_ind_i.get(el.cid, 0.0) if prev_ind_i else 0.0
                    v_prev = prev_ind_v.get(el.cid, 0.0) if prev_ind_v else 0.0
                    if use_trapezoidal:
                        r_eq = (2.0 * ind) / dt + rw
                        v_hist = -((2.0 * ind) / dt - rw) * i_prev - v_prev
                    else:
                        r_eq = (ind / dt) + rw
                        v_hist = -(ind / dt) * i_prev
                    A[br, br] -= r_eq
                    z[br] += v_hist

            elif el.kind == "V":
                np_i = _node_idx(node_idx, el.nodes["p"])
                nn_i = _node_idx(node_idx, el.nodes["n"])
                br = branch_map[el.cid]
                r_ser = max(0.0, float(p.get("internal_resistance_ohm", 0.0)))
                val = _eval_source_at_time(el, t) if is_transient else _eval_source_dc(el)
                if override_params and el.cid in override_params:
                    # Applied during DC sweep directly
                    temp_el = _InternalElement(el.kind, el.cid, el.comp_type, el.label, el.nodes, p)
                    val = _eval_source_at_time(temp_el, t) if is_transient else _eval_source_dc(temp_el)
                if np_i >= 0:
                    A[np_i, br] += 1.0
                    A[br, np_i] += 1.0
                if nn_i >= 0:
                    A[nn_i, br] -= 1.0
                    A[br, nn_i] -= 1.0
                A[br, br] -= r_ser
                z[br] += val

            elif el.kind == "I":
                np_i = _node_idx(node_idx, el.nodes["p"])
                nn_i = _node_idx(node_idx, el.nodes["n"])
                val = _eval_source_at_time(el, t) if is_transient else _eval_source_dc(el)
                _add_rhs(z, np_i, nn_i, val)

            elif el.kind == "VCVS":
                op_i = _node_idx(node_idx, el.nodes["out_p"])
                on_i = _node_idx(node_idx, el.nodes["out_n"])
                cp_i = _node_idx(node_idx, el.nodes["ctrl_p"])
                cn_i = _node_idx(node_idx, el.nodes["ctrl_n"])
                br = branch_map[el.cid]
                gain = float(p.get("gain", 2.0))
                if op_i >= 0:
                    A[op_i, br] += 1.0
                    A[br, op_i] += 1.0
                if on_i >= 0:
                    A[on_i, br] -= 1.0
                    A[br, on_i] -= 1.0
                if cp_i >= 0:
                    A[br, cp_i] -= gain
                if cn_i >= 0:
                    A[br, cn_i] += gain

            elif el.kind == "VCCS":
                gm = float(p.get("transconductance_s", 0.01))
                _add_gm(
                    A,
                    _node_idx(node_idx, el.nodes["out_p"]),
                    _node_idx(node_idx, el.nodes["out_n"]),
                    _node_idx(node_idx, el.nodes["ctrl_p"]),
                    _node_idx(node_idx, el.nodes["ctrl_n"]),
                    gm,
                )

            elif el.kind == "TF":
                # Coupled voltage/current transformer: Vsec = n*Vpri, Ipri + n*Isec = 0
                pp, pn = _node_idx(node_idx, el.nodes["pri_p"]), _node_idx(node_idx, el.nodes["pri_n"])
                sp, sn = _node_idx(node_idx, el.nodes["sec_p"]), _node_idx(node_idx, el.nodes["sec_n"])
                br = branch_map[el.cid]  # secondary current Isec entering sp
                n_ratio = max(1e-3, float(p.get("turns_ratio", 0.1)))
                rw = max(0.01, float(p.get("r_winding_ohm", 0.5)))
                rmag = max(100.0, float(p.get("r_mag_ohm", 10000.0)))
                _add_g(A, pp, pn, 1.0 / rmag)
                # Ipri = -n_ratio * Isec enters pp, exits pn -> contributes -n*Isec leaving pp -> KCL -n_ratio*Isec entering
                if pp >= 0:
                    A[pp, br] -= n_ratio
                if pn >= 0:
                    A[pn, br] += n_ratio
                if sp >= 0:
                    A[sp, br] += 1.0
                    A[br, sp] += 1.0
                if sn >= 0:
                    A[sn, br] -= 1.0
                    A[br, sn] -= 1.0
                if pp >= 0:
                    A[br, pp] -= n_ratio
                if pn >= 0:
                    A[br, pn] += n_ratio
                A[br, br] -= rw

            elif el.kind == "D":
                np_i = _node_idx(node_idx, el.nodes["p"])
                nn_i = _node_idx(node_idx, el.nodes["n"])
                vd = _v(el.nodes["p"], x) - _v(el.nodes["n"], x)
                id_val, gd = _diode_iv(vd, p, el.comp_type)
                i_eq = id_val - gd * vd
                _add_g(A, np_i, nn_i, gd)
                # Current I_d flows from p -> n: leaves p (+gd*Vp - gd*Vn + i_eq), enters n
                _add_rhs(z, nn_i, np_i, i_eq)

            elif el.kind == "Q":
                is_pnp = el.comp_type == "pnp_bjt"
                pol = -1.0 if is_pnp else 1.0
                nb_i = _node_idx(node_idx, el.nodes["b"])
                nc_i = _node_idx(node_idx, el.nodes["c"])
                ne_i = _node_idx(node_idx, el.nodes["e"])
                vb = _v(el.nodes["b"], x)
                vc = _v(el.nodes["c"], x)
                ve = _v(el.nodes["e"], x)
                vbe = pol * (vb - ve)
                vbc = pol * (vb - vc)
                beta_f = max(5.0, float(p.get("beta", 120.0)))
                beta_r = 2.0
                alpha_f = beta_f / (beta_f + 1.0)
                alpha_r = beta_r / (beta_r + 1.0)
                is_a = max(1e-16, float(p.get("is_a", 1e-14)))
                i_f, g_f = _diode_iv(vbe, {"is_a": is_a / alpha_f, "n_ideality": 1.05}, "diode")
                i_r, g_r = _diode_iv(vbc, {"is_a": is_a / alpha_r, "n_ideality": 1.1}, "diode")

                # Transport currents (NPN signs, flipped by pol)
                ic = pol * (alpha_f * i_f - i_r)
                ie = pol * (-i_f + alpha_r * i_r)
                # Conductances wrt terminal voltages
                # dIc/dVb = alpha_f*g_f - g_r; dIc/dVe = -alpha_f*g_f; dIc/dVc = +g_r
                # dIe/dVb = -g_f + alpha_r*g_r; dIe/dVe = +g_f; dIe/dVc = -alpha_r*g_r
                ic_eq = ic - (alpha_f * g_f - g_r) * (vb) - (-alpha_f * g_f) * ve - (g_r) * vc
                ie_eq = ie - (-g_f + alpha_r * g_r) * (vb) - (g_f) * ve - (-alpha_r * g_r) * vc
                ib = -(ic + ie)
                ib_eq = -ic_eq - ie_eq

                # Stamp 3x3 Jacobian into (B, C, E)
                rows_cols = [
                    (nc_i, nb_i, alpha_f * g_f - g_r),
                    (nc_i, ne_i, -alpha_f * g_f),
                    (nc_i, nc_i, g_r),
                    (ne_i, nb_i, -g_f + alpha_r * g_r),
                    (ne_i, ne_i, g_f),
                    (ne_i, nc_i, -alpha_r * g_r),
                    (nb_i, nb_i, (1.0 - alpha_f) * g_f + (1.0 - alpha_r) * g_r),
                    (nb_i, ne_i, -(1.0 - alpha_f) * g_f),
                    (nb_i, nc_i, -(1.0 - alpha_r) * g_r),
                ]
                for ri, ci, val in rows_cols:
                    if ri >= 0 and ci >= 0:
                        A[ri, ci] += val
                if nc_i >= 0:
                    z[nc_i] -= ic_eq
                if ne_i >= 0:
                    z[ne_i] -= ie_eq
                if nb_i >= 0:
                    z[nb_i] -= ib_eq
                _add_g(A, nb_i, ne_i, G_MIN)
                _add_g(A, nc_i, ne_i, G_MIN)

            elif el.kind in ("M", "IGBT"):
                ng_i = _node_idx(node_idx, el.nodes["g"])
                nd_i = _node_idx(node_idx, el.nodes["d" if el.kind == "M" else "c"])
                ns_i = _node_idx(node_idx, el.nodes["s" if el.kind == "M" else "e"])
                vg = _v(el.nodes["g"], x)
                vd = _v(el.nodes["d" if el.kind == "M" else "c"], x)
                vs = _v(el.nodes["s" if el.kind == "M" else "e"], x)
                is_pmos = el.comp_type == "pmos"
                pol = -1.0 if is_pmos else 1.0
                vds = pol * (vd - vs)
                swapped = vds < 0
                if swapped:
                    eff_d, eff_s = ns_i, nd_i
                    vgs_eff = pol * (vg - vd)
                    vds_eff = abs(vds)
                    eff_vd, eff_vs = vs, vd
                else:
                    eff_d, eff_s = nd_i, ns_i
                    vgs_eff = pol * (vg - vs)
                    vds_eff = vds
                    eff_vd, eff_vs = vd, vs

                if el.comp_type == "njfet":
                    vp = float(p.get("vp_v", -3.0))
                    idss = max(1e-4, float(p.get("idss_a", 0.01)))
                    vov = vgs_eff - vp
                    k_j = (2.0 * idss) / max(0.25, vp * vp)
                    vth_eff = vp
                elif el.kind == "IGBT":
                    vth_eff = float(p.get("vge_th_v", 4.5))
                    ron = max(0.02, float(p.get("r_on_ohm", 0.08)))
                    k_j = 1.0 / ron
                else:
                    vth_eff = abs(float(p.get("vth_v", 2.0)))
                    k_j = max(1e-4, float(p.get("kn_a_v2", p.get("kp_a_v2", 0.05))))
                    vov = vgs_eff - vth_eff

                lam = float(p.get("lambda_v_inv", 0.02))
                if vov <= 0.0:
                    id_m = G_MIN * vds_eff
                    gm_m = 0.0
                    gds_m = G_MIN
                elif vds_eff < vov:
                    # Triode / linear region
                    id_m = k_j * (vov * vds_eff - 0.5 * vds_eff * vds_eff) * (1.0 + lam * vds_eff)
                    gm_m = k_j * vds_eff * (1.0 + lam * vds_eff)
                    gds_m = max(G_MIN, k_j * (vov - vds_eff) * (1.0 + lam * vds_eff) + lam * k_j * (vov * vds_eff - 0.5 * vds_eff * vds_eff))
                else:
                    # Saturation region
                    id_m = 0.5 * k_j * (vov ** 2) * (1.0 + lam * vds_eff)
                    gm_m = k_j * vov * (1.0 + lam * vds_eff)
                    gds_m = max(G_MIN, 0.5 * k_j * (vov ** 2) * lam)

                sign_dir = -1.0 if (is_pmos ^ swapped) else 1.0
                # Linearized I_eff leaving eff_d into eff_s with sign_dir:
                # Stamp gds across eff_d <-> eff_s and gm*Vgs_eff
                _add_g(A, eff_d, eff_s, gds_m)
                _add_gm(A, eff_d, eff_s, ng_i, eff_s, sign_dir * gm_m)
                i_lin = gds_m * (eff_vd - eff_vs) + sign_dir * gm_m * (vg - eff_vs)
                i_actual = sign_dir * id_m
                i_eq = i_actual - i_lin
                _add_rhs(z, eff_s, eff_d, i_eq)
                _add_g(A, ng_i, ns_i, 1e-10)

            elif el.kind == "OPAMP":
                inp_i = _node_idx(node_idx, el.nodes["in_p"])
                inn_i = _node_idx(node_idx, el.nodes["in_n"])
                out_i = _node_idx(node_idx, el.nodes["out"])
                ref_i = _node_idx(node_idx, el.nodes.get("ref", "0"))
                rin = max(1e4, float(p.get("r_in_ohm", 2e6)))
                rout = max(1.0, float(p.get("r_out_ohm", 50.0)))
                gain_ol = float(p.get("gain_ol", 100000.0))
                v_rail = abs(float(p.get("v_rail_v", 15.0)))
                v_diff = _v(el.nodes["in_p"], x) - _v(el.nodes["in_n"], x)
                v_ref = _v(el.nodes.get("ref", "0"), x)

                _add_g(A, inp_i, inn_i, 1.0 / rin)
                if el.comp_type == "comparator":
                    v_low = float(p.get("v_low_v", 0.0))
                    v_high = float(p.get("v_high_v", 5.0))
                    mid = 0.5 * (v_high + v_low)
                    span = max(0.1, 0.5 * (v_high - v_low))
                    k_s = 40.0
                    th = math.tanh(max(-15.0, min(15.0, k_s * v_diff)))
                    f_val = mid + span * th
                    df_dv = span * k_s * (1.0 - th * th)
                else:
                    scale = max(1e-6, gain_ol / max(0.1, v_rail))
                    arg = max(-18.0, min(18.0, scale * v_diff))
                    th = math.tanh(arg)
                    f_val = v_ref + v_rail * th
                    df_dv = gain_ol * (1.0 - th * th)

                g_out = 1.0 / rout
                # Output stage Norton equivalent: I_out_src = f(v_diff) / rout -> current entering 'out'
                _add_g(A, out_i, ref_i, g_out)
                # Linearized derivative contributes -g_out*df_dv*(Vin+ - Vin-) leaving out -> _add_gm with -g_out*df_dv
                _add_gm(A, out_i, ref_i, inp_i, inn_i, -g_out * df_dv)
                i_const = g_out * (f_val - df_dv * v_diff - v_ref)
                _add_rhs(z, out_i, ref_i, i_const)

            elif el.kind == "VREG":
                vin_i = _node_idx(node_idx, el.nodes["in"])
                vgnd_i = _node_idx(node_idx, el.nodes["gnd"])
                vout_i = _node_idx(node_idx, el.nodes["out"])
                vreg = float(p.get("v_out_v", 5.0))
                vdrop = float(p.get("v_dropout_v", 1.8))
                rout = max(0.02, float(p.get("r_out_ohm", 0.05)))
                v_in_gnd = _v(el.nodes["in"], x) - _v(el.nodes["gnd"], x)
                v_target = min(vreg, max(0.0, v_in_gnd - vdrop))
                _add_g(A, vin_i, vgnd_i, 1.0 / 2000.0)  # quiescent ground current
                g_out = 1.0 / rout
                _add_g(A, vout_i, vgnd_i, g_out)
                _add_rhs(z, vout_i, vgnd_i, g_out * v_target)

            elif el.kind == "555":
                vg_i = _node_idx(node_idx, el.nodes["gnd"])
                vcc_i = _node_idx(node_idx, el.nodes["vcc"])
                vtg_i = _node_idx(node_idx, el.nodes["trig"])
                vth_i = _node_idx(node_idx, el.nodes["thresh"])
                vout_i = _node_idx(node_idx, el.nodes["out"])
                vdis_i = _node_idx(node_idx, el.nodes["disch"])
                # Internal 5k-5k-5k resistor ladder between Vcc and GND
                _add_g(A, vcc_i, vg_i, 1.0 / 15000.0)
                _add_g(A, vtg_i, vg_i, 1e-8)
                _add_g(A, vth_i, vg_i, 1e-8)

                vcc_val = max(0.0, _v(el.nodes["vcc"], x) - _v(el.nodes["gnd"], x))
                v_thresh = _v(el.nodes["thresh"], x) - _v(el.nodes["gnd"], x)
                v_trig = _v(el.nodes["trig"], x) - _v(el.nodes["gnd"], x)
                if v_thresh >= (2.0 / 3.0) * vcc_val and vcc_val > 2.0:
                    el.state["high"] = False
                elif v_trig <= (1.0 / 3.0) * vcc_val:
                    el.state["high"] = True
                is_high = bool(el.state.get("high", True))
                r_out = 25.0
                v_drv = max(0.0, vcc_val - float(p.get("v_sat_drop_v", 1.2))) if is_high else 0.1
                _add_g(A, vout_i, vg_i, 1.0 / r_out)
                _add_rhs(z, vout_i, vg_i, v_drv / r_out)
                r_disch = 1e8 if is_high else 15.0
                _add_g(A, vdis_i, vg_i, 1.0 / r_disch)

        x_next, ok = _solve_linear_system(A, z)
        if not ok:
            converged = False
            x = x_next
            break

        if not has_nonlinear:
            x = x_next
            break

        delta = x_next - x
        # Gentle NR step damping on node voltages to stabilize steep PN junctions
        max_dv = float(np.max(np.abs(delta[:n_nodes]))) if n_nodes > 0 else 0.0
        if max_dv > 0.5:
            scale = 0.5 / max_dv
            x = x + delta * scale
        else:
            x = x_next

        max_step = float(np.max(np.abs(delta))) if dim > 0 else 0.0
        if max_step < 1e-6 and max_dv < 1e-6:
            break

    return x, node_idx, branch_map, converged, iters_used


def _compute_dc_telemetry(
    compiled: CompiledElectricalNetlist,
    elements: List[_InternalElement],
    x: np.ndarray,
    node_idx: Dict[str, int],
    branch_map: Dict[str, int],
) -> Tuple[Dict[str, float], List[EEEComponentTelemetry], float, float]:
    node_voltages: Dict[str, float] = {"0": 0.0}
    for nname, idx in node_idx.items():
        if not nname.startswith("_int_"):
            node_voltages[nname] = round(float(x[idx]), 6)

    def _v(nname: str) -> float:
        idx = _node_idx(node_idx, nname)
        return float(x[idx]) if idx >= 0 else 0.0

    telemetry: List[EEEComponentTelemetry] = []
    total_supplied = 0.0
    total_dissipated = 0.0

    # First index internal node voltages for composite sub-elements
    def _v_any(nname: str) -> float:
        idx = _node_idx(node_idx, nname)
        return float(x[idx]) if idx >= 0 else 0.0

    sub_currents: Dict[str, float] = {}
    for el in elements:
        if el.kind == "R":
            vd = _v_any(el.nodes["p"]) - _v_any(el.nodes["n"])
            r = max(1e-4, float(el.params.get("resistance_ohm", 1000.0)))
            sub_currents[el.cid] = vd / r
        elif el.kind in ("V", "L"):
            br = branch_map[el.cid]
            sub_currents[el.cid] = float(x[br])
        elif el.kind == "D":
            vd = _v_any(el.nodes["p"]) - _v_any(el.nodes["n"])
            id_val, _ = _diode_iv(vd, el.params, el.comp_type)
            sub_currents[el.cid] = id_val

    for comp in compiled.circuit.components:
        if comp.type == "ground" or comp.type in STANDALONE_BLOCK_TYPES or comp.type in DIGITAL_ONLY_TYPES:
            continue
        cat = EEE_CATALOG_MAP.get(comp.type)
        support = cat.support_level if cat else "full_spice_mna"
        ratings = cat.ratings if cat else None
        lbl = comp.label or comp.id

        # Match primary element
        el_match = next((e for e in elements if e.cid == comp.id or e.cid == f"{comp.id}_i" or e.cid == f"{comp.id}_coil" or e.cid == f"{comp.id}_ch1"), None)
        vd = 0.0
        cur = 0.0
        pwr = 0.0
        region = "normal"
        extra: Dict[str, Any] = {}

        if el_match is not None:
            if el_match.kind == "POT_META":
                vd = _v_any(el_match.nodes["a"]) - _v_any(el_match.nodes["b"])
                vw = _v_any(el_match.nodes["w"])
                i_top = sub_currents.get(f"{comp.id}_top", 0.0)
                i_bot = sub_currents.get(f"{comp.id}_bot", 0.0)
                cur = i_top
                pwr = abs(i_top * (_v_any(el_match.nodes["a"]) - vw)) + abs(i_bot * (vw - _v_any(el_match.nodes["b"])))
                extra = {"v_wiper_v": round(vw, 5)}
            elif el_match.kind == "BRIDGE_META":
                vd = _v_any(el_match.nodes["dc_pos"]) - _v_any(el_match.nodes["dc_neg"])
                cur = abs(sub_currents.get(f"{comp.id}_d1", 0.0)) + abs(sub_currents.get(f"{comp.id}_d2", 0.0))
                pwr = abs(cur * 1.4)
                region = "rectifying"
            elif el_match.kind in ("FILTER_META", "SHAPER_META"):
                vd = _v_any(el_match.nodes["out"]) - _v_any(el_match.nodes["gnd"])
                extra = {"v_in_v": round(_v_any(el_match.nodes["in"]), 5), "v_out_v": round(vd, 5)}
            elif el_match.kind == "R":
                vd = _v_any(el_match.nodes["p"]) - _v_any(el_match.nodes["n"])
                cur = sub_currents.get(el_match.cid, 0.0)
                pwr = max(0.0, vd * cur)
                if comp.type == "fuse":
                    rated = float(el_match.params.get("rated_current_a", 2.0))
                    region = "blown" if el_match.params.get("blown") or abs(cur) > rated else "intact"
                elif comp.type == "circuit_breaker":
                    rated = float(el_match.params.get("trip_current_a", 5.0))
                    region = "tripped" if not el_match.params.get("closed", True) or abs(cur) > rated else "closed"
                elif comp.type == "switch_spst":
                    region = "closed" if el_match.params.get("closed", True) else "open"
                elif comp.type == "relay":
                    pull_in = float(el_match.params.get("pull_in_v", 4.5))
                    region = "energized" if abs(vd) >= pull_in else "de-energized"
            elif el_match.kind == "C":
                vd = _v_any(el_match.nodes["p"]) - _v_any(el_match.nodes["n"])
                cur = 0.0
                region = "charged_dc_open"
                if comp.type == "polarized_capacitor" and vd < -0.5:
                    region = "reverse_polarity_warning"
            elif el_match.kind == "L":
                vd = _v_any(el_match.nodes["p"]) - _v_any(el_match.nodes["n"])
                cur = sub_currents.get(el_match.cid, 0.0)
                pwr = abs(vd * cur)
                region = "dc_short_winding"
            elif el_match.kind == "V":
                vd = _v_any(el_match.nodes["p"]) - _v_any(el_match.nodes["n"])
                cur = sub_currents.get(el_match.cid, 0.0)
                if comp.type in ("ammeter", "wattmeter"):
                    pwr = abs(vd * cur)
                    region = "measuring"
                else:
                    pwr = -(vd * cur)
                    if pwr > 0:
                        total_supplied += pwr
                    region = "supplying" if pwr >= 0 else "absorbing"
            elif el_match.kind == "I":
                vd = _v_any(el_match.nodes["p"]) - _v_any(el_match.nodes["n"])
                cur = _eval_source_dc(el_match)
                pwr = vd * cur
                if pwr > 0:
                    total_supplied += pwr
                region = "supplying" if vd >= 0 else "sinking"
            elif el_match.kind == "D":
                vd = _v_any(el_match.nodes["p"]) - _v_any(el_match.nodes["n"])
                cur = sub_currents.get(el_match.cid, 0.0)
                pwr = max(0.0, vd * cur)
                if comp.type == "led":
                    region = "illuminated" if cur >= 0.002 else ("reverse_biased" if vd < -0.2 else "off")
                    extra = {"brightness_pct": round(min(100.0, max(0.0, (cur / 0.02) * 100.0)), 1)}
                elif comp.type == "zener_diode":
                    vz = abs(float(el_match.params.get("vz_v", 5.1)))
                    if cur > 1e-4:
                        region = "forward_conducting"
                    elif vd <= -(vz - 0.35):
                        region = "zener_breakdown"
                    else:
                        region = "reverse_blocking"
                else:
                    region = "forward_on" if (vd > 0.3 and cur > 1e-4) else "reverse_off"
            elif el_match.kind == "Q":
                vbe = _v_any(el_match.nodes["b"]) - _v_any(el_match.nodes["e"])
                vce = _v_any(el_match.nodes["c"]) - _v_any(el_match.nodes["e"])
                vd = vce
                is_pnp = comp.type == "pnp_bjt"
                pol = -1.0 if is_pnp else 1.0
                if pol * vbe < 0.45:
                    region = "cutoff"
                elif pol * vce < 0.35:
                    region = "saturation"
                else:
                    region = "forward_active"
                extra = {"vbe_v": round(vbe, 4), "vce_v": round(vce, 4)}
            elif el_match.kind in ("M", "IGBT"):
                vgs = _v_any(el_match.nodes["g"]) - _v_any(el_match.nodes["s" if el_match.kind == "M" else "e"])
                vds = _v_any(el_match.nodes["d" if el_match.kind == "M" else "c"]) - _v_any(el_match.nodes["s" if el_match.kind == "M" else "e"])
                vd = vds
                vth = float(el_match.params.get("vth_v", 2.0))
                region = "conducting" if abs(vgs) >= abs(vth) else "cutoff"
                extra = {"vgs_v": round(vgs, 4), "vds_v": round(vds, 4)}
            elif el_match.kind == "OPAMP":
                vd = _v_any(el_match.nodes["out"])
                vdiff = _v_any(el_match.nodes["in_p"]) - _v_any(el_match.nodes["in_n"])
                vrail = abs(float(el_match.params.get("v_rail_v", 15.0)))
                region = "saturated_rail" if abs(vd) >= vrail - 0.1 else "linear"
                extra = {"v_out_v": round(vd, 5), "v_diff_mv": round(vdiff * 1000.0, 4)}
            elif el_match.kind == "VREG":
                vin = _v_any(el_match.nodes["in"]) - _v_any(el_match.nodes["gnd"])
                vout = _v_any(el_match.nodes["out"]) - _v_any(el_match.nodes["gnd"])
                vd = vout
                vdrop = float(el_match.params.get("v_dropout_v", 1.8))
                region = "regulating" if vin >= float(el_match.params.get("v_out_v", 5.0)) + vdrop else "dropout"
                extra = {"v_in_v": round(vin, 4), "v_out_v": round(vout, 4)}

        if el_match and el_match.kind not in ("V", "I"):
            total_dissipated += max(0.0, pwr)

        # Overload & polarity checking
        overloaded = False
        warn_msg: Optional[str] = None
        if ratings:
            if ratings.max_power_w and pwr > ratings.max_power_w:
                overloaded = True
                warn_msg = f"Power {pwr:.3f}W exceeds {ratings.max_power_w}W rating."
            elif ratings.max_current_a and abs(cur) > ratings.max_current_a:
                overloaded = True
                warn_msg = f"Current {abs(cur):.3f}A exceeds {ratings.max_current_a}A rating."
            elif ratings.max_voltage_v and abs(vd) > ratings.max_voltage_v:
                overloaded = True
                warn_msg = f"Voltage {abs(vd):.2f}V exceeds {ratings.max_voltage_v}V rating."
        if region == "reverse_polarity_warning":
            overloaded = True
            warn_msg = "Electrolytic capacitor reverse biased (< -0.5V)!"

        # Conventional vs Electron flow direction labels
        if abs(cur) < 1e-9:
            conv_dir = "0 A (no net flow)"
            elec_dir = "0 A (no net flow)"
        elif cur > 0:
            conv_dir = "p -> n (+)"
            elec_dir = "n -> p (-e)"
        else:
            conv_dir = "n -> p (+)"
            elec_dir = "p -> n (-e)"

        telemetry.append(
            EEEComponentTelemetry(
                component_id=comp.id,
                type=comp.type,
                label=lbl,
                voltage_drop_v=round(vd, 6),
                current_a=round(cur, 6),
                conventional_current_dir=conv_dir,
                electron_flow_dir=elec_dir,
                power_w=round(pwr, 6),
                operating_region=region,
                overloaded=overloaded,
                limit_warning=warn_msg,
                support_level=support,
                extra=extra,
            )
        )

    return telemetry, node_voltages, round(total_supplied, 6), round(total_dissipated, 6)


def solve_dc_op(
    compiled: CompiledElectricalNetlist,
) -> Optional[EEEDcOpResult]:
    """Compute Nonlinear DC Operating Point including two-pass relay actuation."""
    elements, non_ref_nodes, _ = _expand_circuit_to_elements(compiled)
    if not elements:
        return None

    # Pass 1: initial operating point
    x, node_idx, branch_map, conv, iters = _solve_operating_state(elements, non_ref_nodes)

    # Check if any relay coil exceeded pull_in_v; if so re-solve pass 2 with contact closed
    relay_states: Dict[str, bool] = {}
    has_relay = False
    for el in elements:
        if el.comp_type == "relay" and el.cid.endswith("_coil"):
            orig_id = el.cid[:-5]
            has_relay = True
            vp = float(x[node_idx[el.nodes["p"]]]) if el.nodes["p"] in node_idx else 0.0
            vn = float(x[node_idx[el.nodes["n"]]]) if el.nodes["n"] in node_idx else 0.0
            relay_states[orig_id] = abs(vp - vn) >= float(el.params.get("pull_in_v", 4.5))

    if has_relay and any(relay_states.values()):
        elements, non_ref_nodes, _ = _expand_circuit_to_elements(compiled, relay_closed_map=relay_states)
        x, node_idx, branch_map, conv, iters = _solve_operating_state(elements, non_ref_nodes, x_init=x)

    comp_tele, node_v, p_sup, p_dis = _compute_dc_telemetry(compiled, elements, x, node_idx, branch_map)
    return EEEDcOpResult(
        converged=conv,
        iterations=iters,
        node_voltages=node_v,
        components=comp_tele,
        total_power_supplied_w=p_sup,
        total_power_dissipated_w=p_dis,
    )


def solve_dc_sweep(compiled: CompiledElectricalNetlist) -> Optional[EEEDcSweepResult]:
    elements, non_ref_nodes, _ = _expand_circuit_to_elements(compiled)
    if not elements:
        return None

    settings = compiled.circuit.sim_settings
    target_cid = settings.sweep_component_id
    if not target_cid:
        # Auto-select first source or resistor
        for el in elements:
            if el.kind == "V" and el.owner_original:
                target_cid = el.cid
                break
        if not target_cid:
            for el in elements:
                if el.kind == "R" and el.owner_original:
                    target_cid = el.cid
                    break
    if not target_cid:
        return None

    target_el = next((e for e in elements if e.cid == target_cid), None)
    if not target_el:
        return None

    param_name = settings.sweep_param or ("voltage_v" if target_el.kind == "V" else "resistance_ohm")
    steps = max(2, min(120, settings.sweep_steps))
    vals = np.linspace(settings.sweep_start, settings.sweep_stop, steps).tolist()

    node_traces: Dict[str, List[float]] = {n: [] for n in non_ref_nodes if not n.startswith("_int_")}
    current_traces: Dict[str, List[float]] = {target_cid: []}
    prev_x: Optional[np.ndarray] = None

    for val in vals:
        eff_val = max(1e-3, float(val)) if param_name in ("resistance_ohm", "r_load_ohm") else float(val)
        x, node_idx, branch_map, _, _ = _solve_operating_state(
            elements,
            non_ref_nodes,
            x_init=prev_x,
            override_params={target_cid: {param_name: eff_val}},
        )
        prev_x = x
        for n in node_traces:
            node_traces[n].append(round(float(x[node_idx[n]]), 5))
        if target_cid in branch_map:
            current_traces[target_cid].append(round(-float(x[branch_map[target_cid]]), 5))
        elif target_el.kind == "R":
            vp = float(x[node_idx[target_el.nodes["p"]]]) if target_el.nodes["p"] in node_idx else 0.0
            vn = float(x[node_idx[target_el.nodes["n"]]]) if target_el.nodes["n"] in node_idx else 0.0
            current_traces[target_cid].append(round((vp - vn) / eff_val, 5))

    return EEEDcSweepResult(
        component_id=target_cid,
        param=param_name,
        sweep_values=[round(v, 4) for v in vals],
        node_traces=node_traces,
        current_traces=current_traces,
    )


def solve_ac_sweep(compiled: CompiledElectricalNetlist) -> Optional[EEEAcSweepResult]:
    """Complex small-signal frequency response MNA solver (Bode magnitude, phase & |Zin|)."""
    elements, non_ref_nodes, _ = _expand_circuit_to_elements(compiled)
    if not elements or not non_ref_nodes:
        return None

    # Identify AC stimulus source (or first voltage source)
    ac_src: Optional[_InternalElement] = None
    for el in elements:
        if el.kind == "V" and el.comp_type in ("ac_voltage", "sine_generator", "function_generator", "oscillator_wien"):
            ac_src = el
            break
    if ac_src is None:
        ac_src = next((el for el in elements if el.kind == "V" and el.owner_original), None)
    if ac_src is None:
        return None

    # Compute DC operating point to linearize semiconductors at small signal
    x_dc, node_idx, _, _, _ = _solve_operating_state(elements, non_ref_nodes)

    in_node = ac_src.nodes["p"]
    out_node = compiled.circuit.sim_settings.probe_out_node
    if not out_node or out_node not in node_idx:
        # Heuristic: pick last non-ref user node that differs from in_node
        cand = [n for n in non_ref_nodes if not n.startswith("_int_") and n != in_node]
        out_node = cand[-1] if cand else in_node

    s = compiled.circuit.sim_settings
    f_start = max(0.1, float(s.f_start_hz))
    f_stop = max(f_start * 1.1, float(s.f_stop_hz))
    decades = math.log10(f_stop / f_start)
    total_pts = max(8, min(180, int(round(decades * s.points_per_decade)) + 1))
    freqs = np.logspace(math.log10(f_start), math.log10(f_stop), total_pts)

    n_nodes = len(non_ref_nodes)
    branch_map: Dict[str, int] = {}
    b_cur = n_nodes
    for el in elements:
        if el.kind in ("V", "VCVS", "L", "TF"):
            branch_map[el.cid] = b_cur
            b_cur += 1
    dim = b_cur

    def _v_dc(nname: str) -> float:
        idx = _node_idx(node_idx, nname)
        return float(x_dc[idx]) if idx >= 0 else 0.0

    gains_db: List[float] = []
    phases_deg: List[float] = []
    z_in_list: List[float] = []

    for f in freqs:
        w = 2.0 * math.pi * float(f)
        A = np.zeros((dim, dim), dtype=complex)
        z = np.zeros(dim, dtype=complex)
        for ni in range(n_nodes):
            A[ni, ni] += G_MIN

        for el in elements:
            p = el.params
            if el.kind == "R":
                r = max(1e-4, float(p.get("resistance_ohm", 1000.0)))
                _add_g(A, _node_idx(node_idx, el.nodes["p"]), _node_idx(node_idx, el.nodes["n"]), 1.0 / r)
            elif el.kind == "C":
                c = max(1e-15, float(p.get("capacitance_f", 1e-6)))
                esr = max(0.0, float(p.get("esr_ohm", 0.0)))
                yc = (1j * w * c) / (1.0 + 1j * w * c * esr)
                _add_g(A, _node_idx(node_idx, el.nodes["p"]), _node_idx(node_idx, el.nodes["n"]), yc)
            elif el.kind == "L":
                ind = max(1e-12, float(p.get("inductance_h", 1e-3)))
                rw = max(1e-4, float(p.get("r_dc_ohm", 0.2)))
                br = branch_map[el.cid]
                np_i, nn_i = _node_idx(node_idx, el.nodes["p"]), _node_idx(node_idx, el.nodes["n"])
                if np_i >= 0:
                    A[np_i, br] += 1.0
                    A[br, np_i] += 1.0
                if nn_i >= 0:
                    A[nn_i, br] -= 1.0
                    A[br, nn_i] -= 1.0
                A[br, br] -= (rw + 1j * w * ind)
            elif el.kind == "V":
                br = branch_map[el.cid]
                np_i, nn_i = _node_idx(node_idx, el.nodes["p"]), _node_idx(node_idx, el.nodes["n"])
                r_ser = max(0.0, float(p.get("internal_resistance_ohm", 0.0)))
                if np_i >= 0:
                    A[np_i, br] += 1.0
                    A[br, np_i] += 1.0
                if nn_i >= 0:
                    A[nn_i, br] -= 1.0
                    A[br, nn_i] -= 1.0
                A[br, br] -= r_ser
                # 1V small-signal phasor magnitude on target ac_src; others 0V AC
                if el.cid == ac_src.cid:
                    z[br] += 1.0 + 0j
            elif el.kind == "VCVS":
                br = branch_map[el.cid]
                gain = float(p.get("gain", 2.0))
                op_i, on_i = _node_idx(node_idx, el.nodes["out_p"]), _node_idx(node_idx, el.nodes["out_n"])
                cp_i, cn_i = _node_idx(node_idx, el.nodes["ctrl_p"]), _node_idx(node_idx, el.nodes["ctrl_n"])
                if op_i >= 0:
                    A[op_i, br] += 1.0
                    A[br, op_i] += 1.0
                if on_i >= 0:
                    A[on_i, br] -= 1.0
                    A[br, on_i] -= 1.0
                if cp_i >= 0:
                    A[br, cp_i] -= gain
                if cn_i >= 0:
                    A[br, cn_i] += gain
            elif el.kind == "VCCS":
                _add_gm(
                    A,
                    _node_idx(node_idx, el.nodes["out_p"]),
                    _node_idx(node_idx, el.nodes["out_n"]),
                    _node_idx(node_idx, el.nodes["ctrl_p"]),
                    _node_idx(node_idx, el.nodes["ctrl_n"]),
                    float(p.get("transconductance_s", 0.01)),
                )
            elif el.kind == "TF":
                pp, pn = _node_idx(node_idx, el.nodes["pri_p"]), _node_idx(node_idx, el.nodes["pri_n"])
                sp, sn = _node_idx(node_idx, el.nodes["sec_p"]), _node_idx(node_idx, el.nodes["sec_n"])
                br = branch_map[el.cid]
                n_ratio = max(1e-3, float(p.get("turns_ratio", 0.1)))
                rw = max(0.01, float(p.get("r_winding_ohm", 0.5)))
                rmag = max(100.0, float(p.get("r_mag_ohm", 10000.0)))
                _add_g(A, pp, pn, 1.0 / rmag)
                if pp >= 0:
                    A[pp, br] -= n_ratio
                    A[br, pp] -= n_ratio
                if pn >= 0:
                    A[pn, br] += n_ratio
                    A[br, pn] += n_ratio
                if sp >= 0:
                    A[sp, br] += 1.0
                    A[br, sp] += 1.0
                if sn >= 0:
                    A[sn, br] -= 1.0
                    A[br, sn] -= 1.0
                A[br, br] -= rw
            elif el.kind == "D":
                vd = _v_dc(el.nodes["p"]) - _v_dc(el.nodes["n"])
                _, gd = _diode_iv(vd, p, el.comp_type)
                _add_g(A, _node_idx(node_idx, el.nodes["p"]), _node_idx(node_idx, el.nodes["n"]), gd)
            elif el.kind == "OPAMP":
                inp_i, inn_i = _node_idx(node_idx, el.nodes["in_p"]), _node_idx(node_idx, el.nodes["in_n"])
                out_i, ref_i = _node_idx(node_idx, el.nodes["out"]), _node_idx(node_idx, el.nodes.get("ref", "0"))
                rin = max(1e4, float(p.get("r_in_ohm", 2e6)))
                rout = max(1.0, float(p.get("r_out_ohm", 50.0)))
                gain_ol = float(p.get("gain_ol", 100000.0))
                gbw = max(1e3, float(p.get("gbw_hz", 1e6)))
                fp = gbw / max(1.0, gain_ol)
                a_jw = gain_ol / (1.0 + 1j * (float(f) / fp))
                _add_g(A, inp_i, inn_i, 1.0 / rin)
                _add_g(A, out_i, ref_i, 1.0 / rout)
                _add_gm(A, out_i, ref_i, inp_i, inn_i, -(1.0 / rout) * a_jw)

        try:
            x_ac = np.linalg.solve(A, z)
        except np.linalg.LinAlgError:
            x_ac = np.linalg.solve(A + np.eye(dim) * 1e-8, z)

        vp_ac = x_ac[node_idx[in_node]] if in_node in node_idx else 0.0 + 0j
        vn_ac = x_ac[node_idx[ac_src.nodes["n"]]] if ac_src.nodes["n"] in node_idx else 0.0 + 0j
        v_in = vp_ac - vn_ac
        v_out = x_ac[node_idx[out_node]] if out_node in node_idx else 0.0 + 0j
        h = v_out / (v_in if abs(v_in) > 1e-12 else 1.0)
        mag = max(1e-9, abs(h))
        gains_db.append(round(20.0 * math.log10(mag), 3))
        phases_deg.append(round(math.degrees(math.atan2(h.imag, h.real)), 2))

        i_in = -x_ac[branch_map[ac_src.cid]]
        z_in = abs(v_in) / max(1e-9, abs(i_in))
        z_in_list.append(round(min(1e9, z_in), 2))

    max_db = max(gains_db) if gains_db else 0.0
    cutoff_hz: Optional[float] = None
    target_3db = max_db - 3.0
    for idx in range(1, len(gains_db)):
        if (gains_db[idx - 1] >= target_3db > gains_db[idx]) or (gains_db[idx - 1] <= target_3db < gains_db[idx]):
            cutoff_hz = round(float(freqs[idx]), 2)
            break

    res_idx = int(np.argmax(gains_db)) if gains_db else 0
    resonance_hz = round(float(freqs[res_idx]), 2) if (max(gains_db) - min(gains_db) > 1.5 and 0 < res_idx < len(freqs) - 1) else None

    return EEEAcSweepResult(
        input_node=in_node,
        output_node=out_node,
        frequencies_hz=[round(float(v), 3) for v in freqs],
        gain_db=gains_db,
        phase_deg=phases_deg,
        input_impedance_ohm=z_in_list,
        cutoff_3db_hz=cutoff_hz,
        resonance_hz=resonance_hz,
        max_gain_db=round(max_db, 3),
    )


def solve_transient(compiled: CompiledElectricalNetlist) -> Optional[EEETransientResult]:
    """Implicit Backward-Euler / Trapezoidal Transient MNA Solver."""
    elements, non_ref_nodes, _ = _expand_circuit_to_elements(compiled)
    if not elements:
        return None

    s = compiled.circuit.sim_settings
    t_stop = max(1e-6, float(s.t_stop_s))
    dt = max(1e-7, min(t_stop / 10.0, float(s.t_step_s)))
    n_steps = max(25, min(600, int(round(t_stop / dt))))
    dt = t_stop / n_steps

    # Initial DC operating state (t=0) or zeroed caps for pure DC step-response study if AC/pulse missing
    has_time_src = any(
        el.comp_type in ("ac_voltage", "ac_current", "pulse_generator", "sine_generator", "square_generator", "triangle_generator", "function_generator", "oscillator_wien", "pwm_controller", "timer_555")
        for el in elements
    )

    cap_els = [e for e in elements if e.kind == "C"]
    ind_els = [e for e in elements if e.kind == "L"]
    prev_cap_v: Dict[str, float] = {e.cid: 0.0 for e in cap_els}
    prev_cap_i: Dict[str, float] = {e.cid: 0.0 for e in cap_els}
    prev_ind_i: Dict[str, float] = {e.cid: 0.0 for e in ind_els}
    prev_ind_v: Dict[str, float] = {e.cid: 0.0 for e in ind_els}

    if has_time_src:
        x_prev, node_idx, branch_map, _, _ = _solve_operating_state(elements, non_ref_nodes, is_transient=False, t=0.0)
        for c in cap_els:
            vp = float(x_prev[node_idx[c.nodes["p"]]]) if c.nodes["p"] in node_idx else 0.0
            vn = float(x_prev[node_idx[c.nodes["n"]]]) if c.nodes["n"] in node_idx else 0.0
            prev_cap_v[c.cid] = vp - vn
        for l_el in ind_els:
            prev_ind_i[l_el.cid] = float(x_prev[branch_map[l_el.cid]])
    else:
        # Zero initial energy so RC / RLC step charging curves show natural startup clearly!
        x_prev = None

    user_nodes = [n for n in non_ref_nodes if not n.startswith("_int_")]
    track_elems = [
        e for e in elements if e.owner_original and e.kind in ("R", "V", "L", "D", "C")
    ]

    time_list: List[float] = []
    node_traces: Dict[str, List[float]] = {n: [] for n in user_nodes}
    cur_traces: Dict[str, List[float]] = {e.label or e.cid: [] for e in track_elems}
    pwr_traces: Dict[str, List[float]] = {e.label or e.cid: [] for e in track_elems}

    for step_idx in range(n_steps + 1):
        t = step_idx * dt
        use_trap = step_idx >= 2
        x, node_idx, branch_map, _, _ = _solve_operating_state(
            elements,
            non_ref_nodes,
            is_transient=True,
            t=t,
            dt=dt,
            use_trapezoidal=use_trap,
            prev_cap_v=prev_cap_v,
            prev_cap_i=prev_cap_i,
            prev_ind_i=prev_ind_i,
            prev_ind_v=prev_ind_v,
            x_init=x_prev,
        )
        x_prev = x

        def _vn(nname: str) -> float:
            idx = _node_idx(node_idx, nname)
            return float(x[idx]) if idx >= 0 else 0.0

        # Update reactive companion memory states
        cur_cap_i: Dict[str, float] = {}
        for c in cap_els:
            vc_now = _vn(c.nodes["p"]) - _vn(c.nodes["n"])
            c_val = max(1e-15, float(c.params.get("capacitance_f", 1e-6)))
            if use_trap:
                g_eq = (2.0 * c_val) / dt
                ic_now = g_eq * (vc_now - prev_cap_v[c.cid]) - prev_cap_i[c.cid]
            else:
                g_eq = c_val / dt
                ic_now = g_eq * (vc_now - prev_cap_v[c.cid])
            prev_cap_v[c.cid] = vc_now
            prev_cap_i[c.cid] = ic_now
            cur_cap_i[c.cid] = ic_now

        for l_el in ind_els:
            vl_now = _vn(l_el.nodes["p"]) - _vn(l_el.nodes["n"])
            il_now = float(x[branch_map[l_el.cid]])
            prev_ind_v[l_el.cid] = vl_now
            prev_ind_i[l_el.cid] = il_now

        time_list.append(round(t, 7))
        for n in user_nodes:
            node_traces[n].append(round(float(x[node_idx[n]]), 5))

        for el in track_elems:
            key = el.label or el.cid
            vd = _vn(el.nodes["p"]) - _vn(el.nodes["n"])
            if el.kind == "R":
                i_val = vd / max(1e-4, float(el.params.get("resistance_ohm", 1000.0)))
                p_val = vd * i_val
            elif el.kind in ("V", "L"):
                i_val = float(x[branch_map[el.cid]])
                p_val = (-vd * i_val) if el.kind == "V" else (vd * i_val)
            elif el.kind == "C":
                i_val = cur_cap_i.get(el.cid, 0.0)
                p_val = vd * i_val
            elif el.kind == "D":
                i_val, _ = _diode_iv(vd, el.params, el.comp_type)
                p_val = vd * i_val
            else:
                i_val, p_val = 0.0, 0.0
            cur_traces[key].append(round(i_val, 6))
            pwr_traces[key].append(round(p_val, 6))

    return EEETransientResult(
        time_s=time_list,
        node_voltages=node_traces,
        component_currents=cur_traces,
        component_powers=pwr_traces,
    )


def compute_advanced_analysis(
    compiled: CompiledElectricalNetlist,
    dc_op: Optional[EEEDcOpResult],
    ac_sweep: Optional[EEEAcSweepResult],
    transient: Optional[EEETransientResult],
) -> Optional[EEEAdvancedAnalysis]:
    """Compute FFT harmonic spectrum / THD, thermal Johnson noise, sensitivity & efficiency."""
    elements, non_ref_nodes, _ = _expand_circuit_to_elements(compiled)
    if not elements:
        return None

    # Pick output observation node
    out_node = compiled.circuit.sim_settings.probe_out_node
    user_nodes = [n for n in non_ref_nodes if not n.startswith("_int_")]
    if not out_node or out_node not in user_nodes:
        out_node = user_nodes[-1] if user_nodes else None

    # 1. FFT & THD from transient waveform if available
    fft_freqs: List[float] = []
    fft_mags: List[float] = []
    thd_pct: Optional[float] = None
    if transient and out_node and out_node in transient.node_voltages and len(transient.time_s) >= 16:
        y = np.array(transient.node_voltages[out_node], dtype=float)
        dt = transient.time_s[1] - transient.time_s[0]
        if dt > 0:
            y_ac = y - float(np.mean(y))
            spec = np.fft.rfft(y_ac)
            freqs = np.fft.rfftfreq(len(y_ac), d=dt)
            mags = (2.0 / len(y_ac)) * np.abs(spec)
            if len(mags) > 2:
                # Ignore DC bin 0 for fundamental search
                fund_idx = int(np.argmax(mags[1:])) + 1
                fund_mag = float(mags[fund_idx])
                if fund_mag > 1e-6:
                    harm_sq = float(np.sum(mags[fund_idx + 1 :] ** 2))
                    thd_pct = round((math.sqrt(harm_sq) / fund_mag) * 100.0, 3)
            limit_bins = min(30, len(freqs))
            fft_freqs = [round(float(freqs[i]), 2) for i in range(limit_bins)]
            fft_mags = [round(float(mags[i]), 5) for i in range(limit_bins)]

    # 2. Thermal Johnson-Nyquist noise across resistors projected at DC/bandwidth
    r_els = [e for e in elements if e.kind == "R" and e.owner_original]
    bw = ac_sweep.cutoff_3db_hz if (ac_sweep and ac_sweep.cutoff_3db_hz) else 20000.0
    total_r = sum(float(e.params.get("resistance_ohm", 0.0)) for e in r_els)
    v_noise_rms_uv = round(math.sqrt(4.0 * KB_BOLTZMANN * TEMP_KELVIN * max(0.0, total_r) * bw) * 1e6, 4)

    # 3. Finite-difference DC parameter sensitivity wrt output node voltage
    sensitivities: List[Dict[str, Any]] = []
    if out_node and dc_op and out_node in dc_op.node_voltages:
        base_v = dc_op.node_voltages[out_node]
        if abs(base_v) > 1e-6:
            x0, node_idx, _, _, _ = _solve_operating_state(elements, non_ref_nodes)
            for el in elements:
                if not el.owner_original:
                    continue
                if el.kind == "R":
                    p_key = "resistance_ohm"
                elif el.kind == "V" and "voltage_v" in el.params:
                    p_key = "voltage_v"
                else:
                    continue
                p0 = float(el.params.get(p_key, 0.0))
                if abs(p0) < 1e-9:
                    continue
                x1, _, _, _, _ = _solve_operating_state(
                    elements, non_ref_nodes, x_init=x0, override_params={el.cid: {p_key: p0 * 1.05}}
                )
                v1 = float(x1[node_idx[out_node]])
                norm_sens = ((v1 - base_v) / base_v) / 0.05
                sensitivities.append(
                    {
                        "component": el.label,
                        "parameter": p_key,
                        "normalized_sensitivity": round(norm_sens, 4),
                    }
                )
            sensitivities.sort(key=lambda d: abs(d["normalized_sensitivity"]), reverse=True)

    # 4. Efficiency & transfer summary
    eff_pct: Optional[float] = None
    if dc_op and dc_op.total_power_supplied_w > 1e-9:
        # Compute useful load dissipation (non-source internal dissipation)
        eff_pct = round(min(100.0, (dc_op.total_power_dissipated_w / dc_op.total_power_supplied_w) * 100.0), 2)

    transfer_summary = None
    if ac_sweep:
        transfer_summary = (
            f"AC transfer {ac_sweep.input_node} -> {ac_sweep.output_node}: "
            f"peak gain {ac_sweep.max_gain_db:.2f} dB"
            + (f", -3dB cutoff {ac_sweep.cutoff_3db_hz:.1f} Hz" if ac_sweep.cutoff_3db_hz else "")
            + (f", resonance peak {ac_sweep.resonance_hz:.1f} Hz" if ac_sweep.resonance_hz else "")
        )

    return EEEAdvancedAnalysis(
        thd_pct=thd_pct,
        fft_frequencies_hz=fft_freqs,
        fft_magnitudes_v=fft_mags,
        estimated_thermal_noise_uv_rms=v_noise_rms_uv,
        efficiency_pct=eff_pct,
        sensitivities=sensitivities[:10],
        transfer_summary=transfer_summary,
    )
