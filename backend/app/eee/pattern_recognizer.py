from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

from app.eee.validator import CompiledElectricalNetlist, _merged_params, _pin_key
from app.schemas.eee import (
    EEEAcSweepResult,
    EEEDcOpResult,
    EEETopologyDetection,
)


def detect_circuit_topologies(
    compiled: CompiledElectricalNetlist,
    dc_op: Optional[EEEDcOpResult],
    ac_sweep: Optional[EEEAcSweepResult],
    power_res: Optional[Dict[str, Any]],
    machine_res: Optional[Dict[str, Any]],
) -> List[EEETopologyDetection]:
    """Automatically classify circuit topology and pair real equations with solved numbers."""
    comps = compiled.circuit.components
    pnm = compiled.pin_node_map
    detections: List[EEETopologyDetection] = []

    resistors = [c for c in comps if c.type == "resistor"]
    capacitors = [c for c in comps if c.type in ("capacitor", "polarized_capacitor")]
    inductors = [c for c in comps if c.type == "inductor"]
    diodes = [c for c in comps if c.type in ("diode", "zener_diode", "schottky_diode")]
    bridges = [c for c in comps if c.type == "bridge_rectifier"]
    opamps = [c for c in comps if c.type in ("opamp", "inverting_amp", "non_inverting_amp")]
    v_srcs = [c for c in comps if c.type in ("dc_voltage", "battery", "ac_voltage", "sine_generator", "function_generator", "square_generator")]

    # 1. Voltage Divider Recognition (2+ resistors connected sequentially across a source with an intermediate tap)
    if len(resistors) == 2 and not capacitors and not inductors and not diodes and len(v_srcs) >= 1:
        r1 = float(_merged_params(resistors[0]).get("resistance_ohm", 1000.0))
        r2 = float(_merged_params(resistors[1]).get("resistance_ohm", 1000.0))
        vin = float(_merged_params(v_srcs[0]).get("voltage_v", _merged_params(v_srcs[0]).get("amplitude_v", 12.0)))
        r_total = r1 + r2
        v_div = vin * (r2 / max(1e-9, r_total))
        i_div = vin / max(1e-9, r_total)
        sim_v = max((abs(v) for n, v in (dc_op.node_voltages.items() if dc_op else {}) if abs(v) < abs(vin) - 1e-3), default=v_div)
        detections.append(
            EEETopologyDetection(
                detected_type="Resistive Voltage Divider",
                summary=f"Two-resistor series divider across {vin:g}V excitation.",
                equations=[
                    "V_out = V_in * R2 / (R1 + R2)",
                    "I_series = V_in / (R1 + R2)",
                    "R_th = (R1 * R2) / (R1 + R2)",
                ],
                theoretical_metrics={
                    "R_total_ohm": round(r_total, 3),
                    "R_thevenin_ohm": round((r1 * r2) / max(1e-9, r_total), 3),
                    "expected_vout_v": round(v_div, 4),
                    "expected_current_ma": round(i_div * 1000.0, 4),
                },
                simulated_comparison={
                    "dc_tap_voltage_v": round(sim_v, 4),
                    "dc_power_dissipated_w": dc_op.total_power_dissipated_w if dc_op else 0.0,
                },
            )
        )

    # 2. RC First-Order Filter / Charging Network
    passive_filters = [c for c in comps if c.type in ("passive_filter", "active_filter")]
    if (len(resistors) >= 1 and len(capacitors) == 1 and not inductors) or passive_filters:
        if passive_filters:
            pf = _merged_params(passive_filters[0])
            r_val = float(pf.get("r_ohm", 1000.0))
            c_val = float(pf.get("c_f", 159.15e-9))
        else:
            r_val = float(_merged_params(resistors[0]).get("resistance_ohm", 1000.0))
            c_val = float(_merged_params(capacitors[0]).get("capacitance_f", 1e-6))
        tau = r_val * c_val
        fc = 1.0 / max(1e-15, 2.0 * math.pi * tau)
        detections.append(
            EEETopologyDetection(
                detected_type="First-Order RC Network / Filter",
                summary=f"RC network with time constant τ = {tau*1000:.3f} ms and cutoff fc = {fc:.2f} Hz.",
                equations=[
                    "τ = R * C",
                    "f_c(-3dB) = 1 / (2 * π * R * C)",
                    "V_c(t) = V_final * (1 - exp(-t / τ))   [5τ ≈ 99.3% settled]",
                ],
                theoretical_metrics={
                    "time_constant_ms": round(tau * 1000.0, 5),
                    "five_tau_settling_ms": round(5.0 * tau * 1000.0, 5),
                    "theoretical_cutoff_hz": round(fc, 2),
                },
                simulated_comparison={
                    "ac_measured_cutoff_3db_hz": ac_sweep.cutoff_3db_hz if ac_sweep else None,
                    "ac_max_gain_db": ac_sweep.max_gain_db if ac_sweep else None,
                },
            )
        )

    # 3. RLC Resonant Tank
    if resistors and capacitors and inductors:
        r_val = float(_merged_params(resistors[0]).get("resistance_ohm", 10.0))
        l_val = float(_merged_params(inductors[0]).get("inductance_h", 10e-3))
        c_val = float(_merged_params(capacitors[0]).get("capacitance_f", 10e-6))
        f0 = 1.0 / (2.0 * math.pi * math.sqrt(max(1e-18, l_val * c_val)))
        zeta = (r_val / 2.0) * math.sqrt(c_val / max(1e-12, l_val))
        q_factor = (1.0 / max(1e-6, r_val)) * math.sqrt(l_val / max(1e-12, c_val))
        regime = "Underdamped (Oscillatory)" if zeta < 0.98 else ("Critically Damped" if zeta <= 1.02 else "Overdamped")
        detections.append(
            EEETopologyDetection(
                detected_type=f"Second-Order RLC Circuit ({regime})",
                summary=f"Resonant frequency f0 = {f0:.2f} Hz, damping ratio ζ = {zeta:.3f}, Q = {q_factor:.2f}.",
                equations=[
                    "f_0 = 1 / (2 * π * sqrt(L * C))",
                    "ζ = (R / 2) * sqrt(C / L)",
                    "Q = (1 / R) * sqrt(L / C)",
                ],
                theoretical_metrics={
                    "resonant_freq_hz": round(f0, 2),
                    "damping_ratio_zeta": round(zeta, 4),
                    "quality_factor_q": round(q_factor, 3),
                    "damping_regime": regime,
                },
                simulated_comparison={
                    "ac_measured_resonance_hz": ac_sweep.resonance_hz if ac_sweep else None,
                },
            )
        )

    # 4. Rectifier Topology
    if bridges or (diodes and any(v.type == "ac_voltage" for v in v_srcs)):
        is_full = bool(bridges) or len(diodes) >= 4
        ac_src = next((v for v in v_srcs if v.type == "ac_voltage"), v_srcs[0] if v_srcs else None)
        v_peak = float(_merged_params(ac_src).get("amplitude_v", 12.0)) if ac_src else 12.0
        vdrop = 1.4 if is_full else 0.7
        vdc_ideal = ((2.0 if is_full else 1.0) * max(0.0, v_peak - vdrop)) / math.pi
        detections.append(
            EEETopologyDetection(
                detected_type="Full-Wave Bridge Rectifier" if is_full else "Half-Wave Diode Rectifier",
                summary=f"{'Full-wave' if is_full else 'Half-wave'} AC-to-DC rectification from {v_peak:.2f}V peak AC.",
                equations=[
                    "V_dc(unfiltered) = (2 * V_m / π) - 2*V_d" if is_full else "V_dc(unfiltered) = (V_m / π) - V_d",
                    "Ripple factor γ = sqrt((V_rms / V_dc)^2 - 1)",
                ],
                theoretical_metrics={
                    "ac_peak_v": round(v_peak, 3),
                    "unfiltered_avg_dc_v": round(vdc_ideal, 3),
                    "has_smoothing_capacitor": len(capacitors) > 0,
                },
            )
        )

    # 5. Zener Voltage Regulator
    zener = next((c for c in diodes if c.type == "zener_diode"), None)
    if zener and resistors:
        vz = float(_merged_params(zener).get("vz_v", 5.1))
        detections.append(
            EEETopologyDetection(
                detected_type="Zener Shunt Voltage Regulator",
                summary=f"Zener clamp targeting {vz:.2f}V reference voltage.",
                equations=["V_out ≈ V_z (when V_in > V_z)", "I_z = (V_in - V_z)/R_series - I_load"],
                theoretical_metrics={"target_zener_v": vz},
            )
        )

    # 6. Op-Amp Gain Stage
    if opamps:
        detections.append(
            EEETopologyDetection(
                detected_type="Operational Amplifier Stage",
                summary="Feedback op-amp network solved with nonlinear rail saturation.",
                equations=[
                    "Inverting: A_v = -R_f / R_in",
                    "Non-Inverting: A_v = 1 + R_f / R_g",
                ],
                theoretical_metrics={"opamp_count": len(opamps)},
                simulated_comparison={
                    "ac_gain_db": ac_sweep.max_gain_db if ac_sweep else None,
                },
            )
        )

    # 7. Power Electronics / Machines Summary
    if power_res and power_res.get("primary"):
        pr = power_res["primary"]
        detections.append(
            EEETopologyDetection(
                detected_type=f"Power Electronics Converter ({pr.get('topology')})",
                summary=f"Simulated efficiency {pr.get('efficiency_pct', 'N/A')}%, average output {pr.get('vout_avg_v', pr.get('vout_rms_v', pr.get('vdc_avg_v', 0)))} V.",
                equations=["Buck: V_o = D*V_i", "Boost: V_o = V_i/(1-D)", "Buck-Boost: |V_o| = V_i*D/(1-D)"],
                theoretical_metrics=pr.get("traces") and {"vout_ideal": pr.get("vout_ideal_ccm_v")} or {},
            )
        )

    if machine_res and machine_res.get("primary"):
        m = machine_res["primary"]
        detections.append(
            EEETopologyDetection(
                detected_type=f"Electrical Machine ({m.get('machine_type')})",
                summary="Educational electromechanical analytical & dynamic simulation complete.",
                equations=["DC Motor: Va = Eb + Ia*Ra, Te = Kt*Ia", "Induction: T = 3*(Vth^2)*(R2/s) / (w_s * Z^2)"],
                theoretical_metrics={k: v for k, v in m.items() if not isinstance(v, (list, dict))},
            )
        )

    return detections
