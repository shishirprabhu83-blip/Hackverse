from __future__ import annotations

from typing import Any, Dict, List


def _make_rc_filter_circuit() -> Dict[str, Any]:
    return {
        "domain_mode": "analog",
        "components": [
            {"id": "vin", "type": "sine_generator", "label": "Vin (5V)", "position": {"x": 80, "y": 150}, "params": {"amplitude_v": 5.0, "frequency_hz": 1000.0}},
            {"id": "r1", "type": "resistor", "label": "R1 (1kΩ)", "position": {"x": 270, "y": 100}, "params": {"resistance_ohm": 1000.0}},
            {"id": "c1", "type": "capacitor", "label": "C1 (159nF)", "position": {"x": 470, "y": 190}, "rotation": 90, "params": {"capacitance_f": 159.15e-9}},
            {"id": "scope", "type": "oscilloscope", "label": "Scope", "position": {"x": 650, "y": 150}, "params": {}},
            {"id": "gnd", "type": "ground", "label": "GND", "position": {"x": 270, "y": 310}, "params": {}},
        ],
        "wires": [
            {"id": "w1", "source_component": "vin", "source_pin": "p", "target_component": "r1", "target_pin": "p", "net_name": "Vin"},
            {"id": "w2", "source_component": "r1", "source_pin": "n", "target_component": "c1", "target_pin": "p", "net_name": "Vout"},
            {"id": "w3", "source_component": "vin", "source_pin": "p", "target_component": "scope", "target_pin": "ch1"},
            {"id": "w4", "source_component": "r1", "source_pin": "n", "target_component": "scope", "target_pin": "ch2"},
            {"id": "w5", "source_component": "vin", "source_pin": "n", "target_component": "gnd", "target_pin": "gnd"},
            {"id": "w6", "source_component": "c1", "source_pin": "n", "target_component": "gnd", "target_pin": "gnd"},
            {"id": "w7", "source_component": "scope", "source_pin": "gnd", "target_component": "gnd", "target_pin": "gnd"},
        ],
        "sim_settings": {"mode": "all", "t_stop_s": 0.005, "t_step_s": 0.00002, "f_start_hz": 10.0, "f_stop_hz": 100000.0, "probe_out_node": "Vout"},
    }


def _make_voltage_divider_circuit() -> Dict[str, Any]:
    return {
        "domain_mode": "analog",
        "components": [
            {"id": "v1", "type": "dc_voltage", "label": "V_dc (12V)", "position": {"x": 80, "y": 140}, "params": {"voltage_v": 12.0}},
            {"id": "r1", "type": "resistor", "label": "R1 (1kΩ)", "position": {"x": 260, "y": 80}, "params": {"resistance_ohm": 1000.0}},
            {"id": "r2", "type": "resistor", "label": "R2 (2kΩ)", "position": {"x": 450, "y": 180}, "rotation": 90, "params": {"resistance_ohm": 2000.0}},
            {"id": "dmm", "type": "digital_multimeter", "label": "DMM Vout", "position": {"x": 640, "y": 150}, "params": {"mode": "dc_v"}},
            {"id": "gnd", "type": "ground", "label": "GND", "position": {"x": 260, "y": 300}, "params": {}},
        ],
        "wires": [
            {"id": "w1", "source_component": "v1", "source_pin": "p", "target_component": "r1", "target_pin": "p", "net_name": "Vin"},
            {"id": "w2", "source_component": "r1", "source_pin": "n", "target_component": "r2", "target_pin": "p", "net_name": "Vout"},
            {"id": "w3", "source_component": "r2", "source_pin": "p", "target_component": "dmm", "target_pin": "p"},
            {"id": "w4", "source_component": "dmm", "source_pin": "n", "target_component": "gnd", "target_pin": "gnd"},
            {"id": "w5", "source_component": "r2", "source_pin": "n", "target_component": "gnd", "target_pin": "gnd"},
            {"id": "w6", "source_component": "v1", "source_pin": "n", "target_component": "gnd", "target_pin": "gnd"},
        ],
        "sim_settings": {"mode": "all", "t_stop_s": 0.01, "t_step_s": 0.0002, "probe_out_node": "Vout"},
    }


def _make_rlc_circuit() -> Dict[str, Any]:
    return {
        "domain_mode": "analog",
        "components": [
            {"id": "v1", "type": "dc_voltage", "label": "Step 10V", "position": {"x": 80, "y": 150}, "params": {"voltage_v": 10.0}},
            {"id": "r1", "type": "resistor", "label": "R1 (20Ω)", "position": {"x": 230, "y": 100}, "params": {"resistance_ohm": 20.0}},
            {"id": "l1", "type": "inductor", "label": "L1 (10mH)", "position": {"x": 400, "y": 100}, "params": {"inductance_h": 0.01, "r_dc_ohm": 0.2}},
            {"id": "c1", "type": "capacitor", "label": "C1 (10µF)", "position": {"x": 570, "y": 190}, "rotation": 90, "params": {"capacitance_f": 10e-6}},
            {"id": "scope", "type": "oscilloscope", "label": "RLC Scope", "position": {"x": 720, "y": 150}, "params": {}},
            {"id": "gnd", "type": "ground", "label": "GND", "position": {"x": 350, "y": 310}, "params": {}},
        ],
        "wires": [
            {"id": "w1", "source_component": "v1", "source_pin": "p", "target_component": "r1", "target_pin": "p", "net_name": "Vin"},
            {"id": "w2", "source_component": "r1", "source_pin": "n", "target_component": "l1", "target_pin": "p", "net_name": "V_rl"},
            {"id": "w3", "source_component": "l1", "source_pin": "n", "target_component": "c1", "target_pin": "p", "net_name": "Vcap"},
            {"id": "w4", "source_component": "l1", "source_pin": "n", "target_component": "scope", "target_pin": "ch1"},
            {"id": "w5", "source_component": "r1", "source_pin": "n", "target_component": "scope", "target_pin": "ch2"},
            {"id": "w6", "source_component": "c1", "source_pin": "n", "target_component": "gnd", "target_pin": "gnd"},
            {"id": "w7", "source_component": "v1", "source_pin": "n", "target_component": "gnd", "target_pin": "gnd"},
            {"id": "w8", "source_component": "scope", "source_pin": "gnd", "target_component": "gnd", "target_pin": "gnd"},
        ],
        "sim_settings": {"mode": "all", "t_stop_s": 0.01, "t_step_s": 0.00005, "f_start_hz": 50.0, "f_stop_hz": 10000.0, "probe_out_node": "Vcap"},
    }


def _make_bridge_rectifier_circuit() -> Dict[str, Any]:
    return {
        "domain_mode": "power",
        "components": [
            {"id": "vac", "type": "ac_voltage", "label": "12V RMS AC", "position": {"x": 80, "y": 150}, "params": {"amplitude_v": 16.97, "frequency_hz": 50.0}},
            {"id": "br1", "type": "bridge_rectifier", "label": "Bridge DB107", "position": {"x": 290, "y": 140}, "params": {}},
            {"id": "cfilt", "type": "polarized_capacitor", "label": "C_filter 470µF", "position": {"x": 510, "y": 120}, "rotation": 90, "params": {"capacitance_f": 470e-6}},
            {"id": "rload", "type": "resistor", "label": "R_load 1kΩ", "position": {"x": 670, "y": 120}, "rotation": 90, "params": {"resistance_ohm": 1000.0}},
            {"id": "scope", "type": "oscilloscope", "label": "Scope", "position": {"x": 820, "y": 140}, "params": {}},
            {"id": "gnd", "type": "ground", "label": "GND", "position": {"x": 450, "y": 320}, "params": {}},
        ],
        "wires": [
            {"id": "w1", "source_component": "vac", "source_pin": "p", "target_component": "br1", "target_pin": "ac1", "net_name": "AC_P"},
            {"id": "w2", "source_component": "vac", "source_pin": "n", "target_component": "br1", "target_pin": "ac2", "net_name": "AC_N"},
            {"id": "w3", "source_component": "br1", "source_pin": "dc_pos", "target_component": "cfilt", "target_pin": "p", "net_name": "V_DC"},
            {"id": "w4", "source_component": "cfilt", "source_pin": "p", "target_component": "rload", "target_pin": "p"},
            {"id": "w5", "source_component": "br1", "source_pin": "dc_neg", "target_component": "gnd", "target_pin": "gnd"},
            {"id": "w6", "source_component": "cfilt", "source_pin": "n", "target_component": "gnd", "target_pin": "gnd"},
            {"id": "w7", "source_component": "rload", "source_pin": "n", "target_component": "gnd", "target_pin": "gnd"},
            {"id": "w8", "source_component": "rload", "source_pin": "p", "target_component": "scope", "target_pin": "ch1"},
            {"id": "w9", "source_component": "vac", "source_pin": "p", "target_component": "scope", "target_pin": "ch2"},
            {"id": "w10", "source_component": "scope", "source_pin": "gnd", "target_component": "gnd", "target_pin": "gnd"},
        ],
        "sim_settings": {"mode": "transient", "t_stop_s": 0.04, "t_step_s": 0.0002, "probe_out_node": "V_DC"},
    }


def _make_opamp_inverting_circuit() -> Dict[str, Any]:
    return {
        "domain_mode": "analog",
        "components": [
            {"id": "vin", "type": "sine_generator", "label": "Vin (1V pk)", "position": {"x": 80, "y": 150}, "params": {"amplitude_v": 1.0, "frequency_hz": 500.0, "dc_offset_v": 1.0}},
            {"id": "amp1", "type": "inverting_amp", "label": "Inverting -10x", "position": {"x": 320, "y": 140}, "params": {"rin_ohm": 1000.0, "rf_ohm": 10000.0, "v_rail_v": 15.0}},
            {"id": "rload", "type": "resistor", "label": "R_load 10k", "position": {"x": 540, "y": 180}, "rotation": 90, "params": {"resistance_ohm": 10000.0}},
            {"id": "scope", "type": "oscilloscope", "label": "Scope", "position": {"x": 700, "y": 140}, "params": {}},
            {"id": "gnd", "type": "ground", "label": "GND", "position": {"x": 320, "y": 310}, "params": {}},
        ],
        "wires": [
            {"id": "w1", "source_component": "vin", "source_pin": "p", "target_component": "amp1", "target_pin": "in", "net_name": "Vin"},
            {"id": "w2", "source_component": "amp1", "source_pin": "out", "target_component": "rload", "target_pin": "p", "net_name": "Vout"},
            {"id": "w3", "source_component": "vin", "source_pin": "p", "target_component": "scope", "target_pin": "ch1"},
            {"id": "w4", "source_component": "amp1", "source_pin": "out", "target_component": "scope", "target_pin": "ch2"},
            {"id": "w5", "source_component": "vin", "source_pin": "n", "target_component": "gnd", "target_pin": "gnd"},
            {"id": "w6", "source_component": "amp1", "source_pin": "gnd", "target_component": "gnd", "target_pin": "gnd"},
            {"id": "w7", "source_component": "rload", "source_pin": "n", "target_component": "gnd", "target_pin": "gnd"},
            {"id": "w8", "source_component": "scope", "source_pin": "gnd", "target_component": "gnd", "target_pin": "gnd"},
        ],
        "sim_settings": {"mode": "all", "t_stop_s": 0.006, "t_step_s": 0.00003, "probe_out_node": "Vout"},
    }


def _make_buck_circuit() -> Dict[str, Any]:
    return {
        "domain_mode": "power",
        "components": [
            {"id": "buck1", "type": "buck_converter", "label": "24V->12V Buck", "position": {"x": 280, "y": 160}, "params": {"vin_v": 24.0, "duty_cycle_pct": 50.0, "f_sw_hz": 20000.0, "l_h": 470e-6, "c_f": 100e-6, "r_load_ohm": 10.0}},
        ],
        "wires": [],
        "sim_settings": {"mode": "power_electronics"},
    }


def _make_induction_motor_circuit() -> Dict[str, Any]:
    return {
        "domain_mode": "machine",
        "components": [
            {"id": "im1", "type": "induction_motor_3ph", "label": "400V 4-Pole 3Φ Motor", "position": {"x": 280, "y": 160}, "params": {"v_line_v": 400.0, "freq_hz": 50.0, "poles": 4}},
        ],
        "wires": [],
        "sim_settings": {"mode": "machine", "load_torque_nm": 18.0},
    }


def _make_dc_motor_circuit() -> Dict[str, Any]:
    return {
        "domain_mode": "machine",
        "components": [
            {"id": "m1", "type": "dc_motor", "label": "24V PM DC Motor", "position": {"x": 300, "y": 160}, "params": {"va_rated_v": 24.0, "ra_ohm": 1.2, "ke_v_rad_s": 0.18, "kt_nm_a": 0.18}},
        ],
        "wires": [],
        "sim_settings": {"mode": "machine", "load_torque_nm": 0.4},
    }


def _make_seq_counter_circuit() -> Dict[str, Any]:
    return {
        "domain_mode": "digital",
        "components": [
            {"id": "clk1", "type": "clock_generator", "label": "CLK 1kHz", "position": {"x": 90, "y": 140}, "params": {"frequency_hz": 1000.0}},
            {"id": "cnt1", "type": "counter_4bit", "label": "4-Bit Counter", "position": {"x": 300, "y": 130}, "params": {}},
            {"id": "seg1", "type": "seven_segment", "label": "Hex Display", "position": {"x": 540, "y": 130}, "params": {}},
            {"id": "la1", "type": "logic_analyzer", "label": "Logic Analyzer", "position": {"x": 540, "y": 290}, "params": {}},
        ],
        "wires": [
            {"id": "w1", "source_component": "clk1", "source_pin": "clk", "target_component": "cnt1", "target_pin": "clk"},
            {"id": "w2", "source_component": "cnt1", "source_pin": "q0", "target_component": "seg1", "target_pin": "d0"},
            {"id": "w3", "source_component": "cnt1", "source_pin": "q1", "target_component": "seg1", "target_pin": "d1"},
            {"id": "w4", "source_component": "cnt1", "source_pin": "q2", "target_component": "seg1", "target_pin": "d2"},
            {"id": "w5", "source_component": "cnt1", "source_pin": "q3", "target_component": "seg1", "target_pin": "d3"},
            {"id": "w6", "source_component": "cnt1", "source_pin": "q0", "target_component": "la1", "target_pin": "ch0"},
            {"id": "w7", "source_component": "cnt1", "source_pin": "q1", "target_component": "la1", "target_pin": "ch1"},
        ],
        "sim_settings": {"mode": "digital_sequential", "clock_cycles": 12},
    }


def _make_norton_thevenin_circuit() -> Dict[str, Any]:
    return {
        "domain_mode": "analog",
        "components": [
            {"id": "v1", "type": "dc_voltage", "label": "Vs (10V, 2Ω)", "position": {"x": 80, "y": 150}, "params": {"voltage_v": 10.0, "internal_resistance_ohm": 2.0}},
            {"id": "rl", "type": "resistor", "label": "R_load (8Ω)", "position": {"x": 300, "y": 150}, "rotation": 90, "params": {"resistance_ohm": 8.0}},
            {"id": "am1", "type": "ammeter", "label": "I_load", "position": {"x": 200, "y": 80}, "params": {}},
            {"id": "vm1", "type": "voltmeter", "label": "V_load", "position": {"x": 450, "y": 150}, "params": {}},
            {"id": "gnd", "type": "ground", "label": "GND", "position": {"x": 200, "y": 300}, "params": {}},
        ],
        "wires": [
            {"id": "w1", "source_component": "v1", "source_pin": "p", "target_component": "am1", "target_pin": "p"},
            {"id": "w2", "source_component": "am1", "source_pin": "n", "target_component": "rl", "target_pin": "p", "net_name": "Vload"},
            {"id": "w3", "source_component": "rl", "source_pin": "p", "target_component": "vm1", "target_pin": "p"},
            {"id": "w4", "source_component": "v1", "source_pin": "n", "target_component": "gnd", "target_pin": "gnd"},
            {"id": "w5", "source_component": "rl", "source_pin": "n", "target_component": "gnd", "target_pin": "gnd"},
            {"id": "w6", "source_component": "vm1", "source_pin": "n", "target_component": "gnd", "target_pin": "gnd"},
        ],
        "sim_settings": {"mode": "all", "sweep_component_id": "v1", "sweep_param": "voltage_v", "sweep_start": 0.0, "sweep_stop": 20.0, "probe_out_node": "Vload"},
    }


def _make_bjt_amp_circuit() -> Dict[str, Any]:
    return {
        "domain_mode": "analog",
        "components": [
            {"id": "vcc", "type": "dc_voltage", "label": "VCC (12V)", "position": {"x": 90, "y": 90}, "params": {"voltage_v": 12.0}},
            {"id": "rc", "type": "resistor", "label": "Rc (1kΩ)", "position": {"x": 290, "y": 90}, "rotation": 90, "params": {"resistance_ohm": 1000.0}},
            {"id": "rb", "type": "resistor", "label": "Rb (100kΩ)", "position": {"x": 210, "y": 190}, "params": {"resistance_ohm": 100000.0}},
            {"id": "q1", "type": "npn_bjt", "label": "Q1 NPN", "position": {"x": 400, "y": 210}, "params": {"beta": 120.0}},
            {"id": "gnd", "type": "ground", "label": "GND", "position": {"x": 290, "y": 330}, "params": {}},
        ],
        "wires": [
            {"id": "w1", "source_component": "vcc", "source_pin": "p", "target_component": "rc", "target_pin": "p", "net_name": "VCC"},
            {"id": "w2", "source_component": "vcc", "source_pin": "p", "target_component": "rb", "target_pin": "p"},
            {"id": "w3", "source_component": "rb", "source_pin": "n", "target_component": "q1", "target_pin": "b", "net_name": "Vb"},
            {"id": "w4", "source_component": "rc", "source_pin": "n", "target_component": "q1", "target_pin": "c", "net_name": "Vc"},
            {"id": "w5", "source_component": "q1", "source_pin": "e", "target_component": "gnd", "target_pin": "gnd"},
            {"id": "w6", "source_component": "vcc", "source_pin": "n", "target_component": "gnd", "target_pin": "gnd"},
        ],
        "sim_settings": {"mode": "all", "probe_out_node": "Vc"},
    }


def _make_transformer_power_circuit() -> Dict[str, Any]:
    return {
        "domain_mode": "power",
        "components": [
            {"id": "tx1", "type": "transformer_1ph", "label": "230V/46V Transformer", "position": {"x": 290, "y": 150}, "params": {"turns_ratio": 0.2, "r_eq_ohm": 0.4, "core_loss_w": 15.0, "kva_rating": 2.0}},
        ],
        "wires": [],
        "sim_settings": {"mode": "machine"},
    }


EEE_CURRICULUM_EXPERIMENTS: List[Dict[str, Any]] = [
    {
        "id": "exp_voltage_divider",
        "subject": "Basic Electrical Engineering",
        "difficulty": "Beginner",
        "title": "Ohm's Law & Resistive Voltage Divider",
        "objective": "Verify KVL, KCL, and voltage division across two series resistors powered by a 12V DC supply.",
        "required_components": ["DC Voltage Source (12V)", "Resistors (1kΩ, 2kΩ)", "Digital Multimeter", "Ground"],
        "theory": "By Kirchhoff's Voltage Law, the supply voltage divides proportionally to branch resistances while carrying identical series current.",
        "formulas": ["V_out = V_in * R2 / (R1 + R2)", "I = V_in / (R1 + R2)", "P_total = V_in * I"],
        "instructions": [
            "Load the Voltage Divider template into the Lab Workspace.",
            "Click RUN to compute DC Operating Point & Auto-Topology check.",
            "Compare DMM probe reading V_out against expected 8.000V.",
        ],
        "expected_results": "V_out = 8.00 V, Series I = 4.00 mA, Total Power = 48.0 mW",
        "circuit_json": _make_voltage_divider_circuit(),
    },
    {
        "id": "exp_internal_resistance",
        "subject": "Network Theory",
        "difficulty": "Beginner",
        "title": "Thévenin Source Loading & Power Transfer",
        "objective": "Measure terminal voltage sag and maximum power transfer with non-zero internal source resistance.",
        "required_components": ["DC Voltage Source (10V, R_int=2Ω)", "Load Resistor (8Ω)", "Ammeter", "Voltmeter"],
        "theory": "Real sources exhibit voltage drop I*R_int across internal resistance; terminal voltage rises linearly on DC sweep.",
        "formulas": ["V_load = V_s * R_L / (R_int + R_L)", "I_load = V_s / (R_int + R_L)"],
        "instructions": [
            "Open in Lab and click RUN to measure I_load = 1.0 A and V_load = 8.0 V.",
            "Vary Load Resistor R_L from 0.5 Ω to 20 Ω to observe maximum power transfer when R_L = R_int = 2 Ω.",
        ],
        "expected_results": "With R_int=2Ω, R_L=8Ω -> I = 1.00 A, V_load = 8.00 V, Efficiency = 80%",
        "circuit_json": _make_norton_thevenin_circuit(),
    },
    {
        "id": "exp_rc_lowpass",
        "subject": "Signals and Systems",
        "difficulty": "Beginner",
        "title": "First-Order RC Low-Pass Filter & Bode Plot",
        "objective": "Measure -3 dB cutoff frequency and phase lag across an RC filter (R=1kΩ, C=159.15nF).",
        "required_components": ["Sine Generator", "Resistor (1kΩ)", "Capacitor (159.15nF)", "Oscilloscope", "Ground"],
        "theory": "Capacitive reactance Xc = 1/(2πfC) attenuates high frequencies above fc = 1/(2πRC) at -20 dB/decade with -45° phase at fc.",
        "formulas": ["f_c = 1 / (2 * π * R * C)", "|H(jω)| = 1 / sqrt(1 + (ωRC)^2)", "∠H(jω) = -atan(ωRC)"],
        "instructions": [
            "Run All Analysis Modes (AC Bode + Transient).",
            "Inspect AC Bode Plot to locate -3 dB cutoff near 1000 Hz.",
            "Use Oscilloscope cursor on CH1 vs CH2 to observe phase shift.",
        ],
        "expected_results": "Cutoff f_c ≈ 1000 Hz, Gain(fc) = -3.01 dB, Phase(fc) = -45°",
        "circuit_json": _make_rc_filter_circuit(),
    },
    {
        "id": "exp_rlc_resonance",
        "subject": "Electrical Circuit Analysis",
        "difficulty": "Intermediate",
        "title": "Series RLC Underdamped Step Response & Resonance",
        "objective": "Analyze resonant peaking, damping ratio ζ, and ringing oscillations in a series RLC circuit.",
        "required_components": ["DC Voltage Source", "Resistor (20Ω)", "Inductor (10mH)", "Capacitor (10µF)", "Oscilloscope"],
        "theory": "Energy oscillates between magnetic (L) and electric (C) fields when ζ = (R/2)√(C/L) < 1.",
        "formulas": ["f_0 = 1 / (2 * π * sqrt(L * C))", "ζ = (R / 2) * sqrt(C / L)"],
        "instructions": [
            "Run Transient & AC analysis.",
            "Observe capacitor voltage overshoot and decaying oscillation in Oscilloscope.",
            "Verify resonance f0 ≈ 503.3 Hz in AC Bode plot.",
        ],
        "expected_results": "f0 ≈ 503.3 Hz, ζ ≈ 0.316 (Underdamped), overshoot peaking on CH1.",
        "circuit_json": _make_rlc_circuit(),
    },
    {
        "id": "exp_opamp_inverting",
        "subject": "Analog Electronics",
        "difficulty": "Intermediate",
        "title": "Op-Amp Inverting Amplifier & Rail Saturation",
        "objective": "Verify closed-loop inverting voltage gain Av = -Rf/Rin and observe ±15V rail clipping.",
        "required_components": ["Sine Generator", "Inverting Amplifier Block (-10x)", "Load Resistor", "Oscilloscope"],
        "theory": "Negative feedback forces virtual ground at the inverting input, fixing gain at -Rf/Rin until output hits ±Vrail.",
        "formulas": ["V_out = -(R_f / R_in) * V_in", "G_dB = 20 * log10(|R_f / R_in|)"],
        "instructions": [
            "Run simulation with DC Offset 1V + 1Vpk Sine (-10x -> hits rail saturation near -15V!).",
            "Reduce DC offset on Vin to 0V and amplitude to 1V to confirm clean -10V inverted sine wave.",
        ],
        "expected_results": "Closed-loop gain = -10.0 (-10 V/V, 180° inverted); rail clipping at -15V when biased.",
        "circuit_json": _make_opamp_inverting_circuit(),
    },
    {
        "id": "exp_bjt_bias",
        "subject": "Analog Electronics",
        "difficulty": "Intermediate",
        "title": "NPN BJT Common-Emitter DC Q-Point Biasing",
        "objective": "Analyze Base-Emitter forward drop Vbe ~ 0.68V and active/saturation Q-point using Ebers-Moll equations.",
        "required_components": ["DC 12V Supply", "Rc (1kΩ)", "Rb (100kΩ)", "NPN BJT (β=120)", "Ground"],
        "theory": "Collector current Ic ≈ β * Ib reduces collector voltage Vc = Vcc - Ic*Rc above Vce(sat).",
        "formulas": ["I_b ≈ (V_cc - 0.7) / R_b", "I_c ≈ β * I_b (until saturation)", "V_c = V_cc - I_c * R_c"],
        "instructions": [
            "Run DC Operating Point analysis.",
            "Inspect Q1 telemetry to confirm operating region ('saturation' with Rb=100kΩ -> try raising Rb to 300kΩ for 'forward_active').",
        ],
        "expected_results": "Rb=100kΩ yields Ib ≈ 113µA driving Q1 toward saturation; Rb=300kΩ centers Vc ≈ 7.5V (active).",
        "circuit_json": _make_bjt_amp_circuit(),
    },
    {
        "id": "exp_bridge_rectifier",
        "subject": "Power Electronics",
        "difficulty": "Intermediate",
        "title": "Full-Wave Bridge Rectifier & Capacitor Ripple Filter",
        "objective": "Simulate AC-to-DC full-wave diode rectification and measure DC output ripple across a smoothing capacitor.",
        "required_components": ["12Vrms AC Source", "Bridge Rectifier", "Electrolytic Capacitor (470µF)", "Load Resistor (1kΩ)", "Oscilloscope"],
        "theory": "Four PN diodes steer both AC half-cycles into positive DC while C_filter holds peak voltage between peaks minus 2*Vf (~1.4V).",
        "formulas": ["V_dc_peak ≈ V_m - 2 * V_f", "V_ripple_pp ≈ I_load / (2 * f * C)"],
        "instructions": [
            "Run Transient Analysis across 40 ms (two 50 Hz cycles).",
            "Compare CH2 AC sine input vs CH1 smoothed DC rail (~15.5V DC with small ripple).",
        ],
        "expected_results": "Peak DC ~15.4V with low ripple factor; ~1.4V double diode conduction drop.",
        "circuit_json": _make_bridge_rectifier_circuit(),
    },
    {
        "id": "exp_buck_converter",
        "subject": "Power Electronics",
        "difficulty": "Advanced",
        "title": "PWM Step-Down Buck Converter in CCM",
        "objective": "Analyze inductor current triangle ripple ΔIL, output voltage ripple, and conversion efficiency in a 24V->12V Buck Converter.",
        "required_components": ["DC-DC Buck Converter Module"],
        "theory": "PWM duty ratio D sets steady-state CCM output Vout = D * Vin while L and C filter switching harmonics at 20 kHz.",
        "formulas": ["V_out = D * V_in", "ΔI_L = (V_in - V_out) * D / (L * f_sw)"],
        "instructions": [
            "Click RUN in Power Electronics mode.",
            "Vary Duty Cycle from 25% to 75% and inspect V_out vs ideal D*V_in.",
        ],
        "expected_results": "At D=50%, Vin=24V -> Vout ≈ 11.6V (after diode/switch losses), high efficiency > 90%.",
        "circuit_json": _make_buck_circuit(),
    },
    {
        "id": "exp_induction_motor",
        "subject": "Electrical Machines",
        "difficulty": "Advanced",
        "title": "Three-Phase Induction Motor Torque-Slip Curve (Steinmetz)",
        "objective": "Compute synchronous speed, starting/breakdown torque, slip, power factor, and efficiency via IEEE per-phase equivalent circuit.",
        "required_components": ["Three-Phase Induction Motor"],
        "theory": "Rotor induced EMF and torque depend critically on slip s = (Ns - N)/Ns.",
        "formulas": ["N_s = 120 * f / P", "T_em = (3 / ω_s) * V_th^2 * (R2/s) / ((R_th + R2/s)^2 + (X_th + X2)^2)"],
        "instructions": [
            "Run Electrical Machine analysis with Load Torque = 18 Nm.",
            "Examine Torque-Speed curve and operating slip (~3-5%).",
        ],
        "expected_results": "N_sync = 1500 RPM, Operating Speed ≈ 1445 RPM at 18 Nm, PF ≈ 0.85 lagging.",
        "circuit_json": _make_induction_motor_circuit(),
    },
    {
        "id": "exp_dc_motor_control",
        "subject": "Control Systems",
        "difficulty": "Intermediate",
        "title": "Permanent-Magnet DC Motor Electromechanical Transient Step",
        "objective": "Observe armature inrush current spike decaying as back-EMF rises during motor acceleration.",
        "required_components": ["DC Shunt / PM Motor"],
        "theory": "At t=0 speed ω=0 so Eb=0 and inrush I_a(0)=Va/Ra; back-EMF grows until torque balances load.",
        "formulas": ["V_a = K_e * ω + I_a * R_a + L_a * dI_a/dt", "J * dω/dt = K_t * I_a - T_L - B * ω"],
        "instructions": [
            "Run Machine transient analysis.",
            "Increase Load Torque parameter and observe higher steady current & lower speed (speed droop).",
        ],
        "expected_results": "Peak starting inrush followed by steady speed (~1150 RPM) and balanced electromagnetic torque.",
        "circuit_json": _make_dc_motor_circuit(),
    },
    {
        "id": "exp_power_transformer",
        "subject": "Power Systems",
        "difficulty": "Beginner",
        "title": "Single-Phase Power Transformer Efficiency & Core/Copper Losses",
        "objective": "Evaluate step-down ratio, iron core losses, full-load copper I²R losses, and net transformer efficiency.",
        "required_components": ["Single-Phase Power Transformer"],
        "theory": "Maximum efficiency occurs when fixed iron core hysteresis/eddy loss equals variable copper I²R loss.",
        "formulas": ["V2 / V1 = N2 / N1", "η = P_out / (P_out + P_core + P_cu)"],
        "instructions": [
            "Run Machine/Transformer analysis to inspect secondary voltage, copper loss, core loss, and η%.",
        ],
        "expected_results": "230V -> 46V step-down with efficiency > 95% at rated kVA.",
        "circuit_json": _make_transformer_power_circuit(),
    },
    {
        "id": "exp_seq_counter",
        "subject": "Digital Electronics",
        "difficulty": "Beginner",
        "title": "4-Bit Synchronous Binary Counter & Logic Analyzer",
        "objective": "Simulate sequential edge-triggered counting across 12 clock cycles driving a 7-Segment Hex Display and Logic Analyzer.",
        "required_components": ["Clock Generator", "4-Bit Counter", "7-Segment Display", "Logic Analyzer"],
        "theory": "Rising clock edges advance modulo-16 register state Q3..Q0 from 0 through F sequentially.",
        "formulas": ["Q(n+1) = (Q(n) + 1) mod 16", "f_Q0 = f_clk / 2, f_Q1 = f_clk / 4"],
        "instructions": [
            "Run Digital/Sequential Simulation.",
            "Inspect Logic Analyzer waveforms showing frequency division by 2 across Q0, Q1, Q2, Q3 and Hex digits 0..B.",
        ],
        "expected_results": "Sequential hex progression 0, 1, 2, ... B across 12 clock cycles.",
        "circuit_json": _make_seq_counter_circuit(),
    },
    {
        "id": "exp_dmm_instrumentation",
        "subject": "Instrumentation and Measurements",
        "difficulty": "Beginner",
        "title": "Voltmeter/Ammeter Circuit Probing & Error Diagnostics",
        "objective": "Understand high-Z voltmeter parallel probing vs low-Z ammeter series sensing and detect missing ground errors.",
        "required_components": ["DC Source", "Resistors", "Voltmeter", "Ammeter", "Ground"],
        "theory": "Ideal voltmeters present megaohm input impedance to avoid loading circuits, while ammeters present milliohm series shunts.",
        "formulas": ["V_meas ≈ V_true (for R_meter >> R_load)", "I_meas = I_branch"],
        "instructions": [
            "Load and simulate to observe high-accuracy V_load & I_load readouts.",
            "Try deleting Ground temporarily and click Validate Circuit to test diagnostic detection!",
        ],
        "expected_results": "8.00V voltmeter reading, 1.00A ammeter reading; missing GND triggers crisp error guidance.",
        "circuit_json": _make_norton_thevenin_circuit(),
    },
]
