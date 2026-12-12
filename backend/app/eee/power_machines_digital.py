from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

import numpy as np

from app.eee.validator import (
    DIGITAL_ONLY_TYPES,
    CompiledElectricalNetlist,
    _merged_params,
    _pin_key,
)
from app.schemas.eee import EEEDcOpResult

POWER_BLOCK_TYPES = {
    "buck_converter",
    "boost_converter",
    "buck_boost_converter",
    "dc_ac_inverter",
    "controlled_rectifier",
}

MACHINE_BLOCK_TYPES = {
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
}


def _simulate_buck_boost_ode(
    mode: str, params: Dict[str, Any]
) -> Dict[str, Any]:
    vin = max(0.1, float(params.get("vin_v", 24.0 if mode == "buck_converter" else 12.0)))
    duty = max(5.0, min(92.0, float(params.get("duty_cycle_pct", 50.0)))) / 100.0
    fsw = max(500.0, float(params.get("f_sw_hz", 20000.0)))
    ind = max(1e-6, float(params.get("l_h", 330e-6)))
    cap = max(1e-6, float(params.get("c_f", 100e-6)))
    rload = max(0.5, float(params.get("r_load_ohm", 10.0)))
    rsw = max(0.01, float(params.get("r_sw_ohm", 0.05)))
    vf_d = 0.7

    period = 1.0 / fsw
    substeps = 24
    dt = period / substeps
    total_cycles = 120

    il = 0.0
    vc = 0.0
    times: List[float] = []
    vout_trace: List[float] = []
    il_trace: List[float] = []
    pwm_trace: List[float] = []
    p_in_acc = 0.0
    p_out_acc = 0.0
    sample_count = 0

    for cyc in range(total_cycles):
        for s in range(substeps):
            t = (cyc + s / substeps) * period
            switch_on = (s / substeps) < duty

            if mode == "buck_converter":
                if switch_on:
                    v_l = vin - il * rsw - vc
                    i_src = il
                else:
                    if il > 0.0:
                        v_l = -vf_d - vc
                    else:
                        il = 0.0
                        v_l = 0.0
                    i_src = 0.0
                il = max(0.0, il + (v_l / ind) * dt)
                ic = il - (vc / rload)
                vc = vc + (ic / cap) * dt
                vout_inst = vc
            elif mode == "boost_converter":
                if switch_on:
                    v_l = vin - il * rsw
                    ic = -(vc / rload)
                    i_src = il
                else:
                    if il > 0.0:
                        v_l = vin - vc - vf_d
                        ic = il - (vc / rload)
                        i_src = il
                    else:
                        il = 0.0
                        v_l = 0.0
                        ic = -(vc / rload)
                        i_src = 0.0
                il = max(0.0, il + (v_l / ind) * dt)
                vc = max(0.0, vc + (ic / cap) * dt)
                vout_inst = vc
            else:  # buck_boost_converter (inverting magnitude tracked in negative vc)
                if switch_on:
                    v_l = vin - il * rsw
                    ic = -(vc / rload)
                    i_src = il
                else:
                    if il > 0.0:
                        # Output capacitor charges negatively: vc <= 0
                        v_l = vc - vf_d
                        ic = -il - (vc / rload)
                    else:
                        il = 0.0
                        v_l = 0.0
                        ic = -(vc / rload)
                    i_src = 0.0
                il = max(0.0, il + (v_l / ind) * dt)
                vc = min(0.0, vc + (ic / cap) * dt)
                vout_inst = vc

            # Keep last 6 switching cycles cleanly for sharp oscilloscope visualization
            if cyc >= total_cycles - 6:
                times.append(round(t, 7))
                vout_trace.append(round(vout_inst, 4))
                il_trace.append(round(il, 4))
                pwm_trace.append(10.0 if switch_on else 0.0)
                p_in_acc += vin * max(0.0, i_src)
                p_out_acc += (vout_inst ** 2) / rload
                sample_count += 1

    vout_arr = np.array(vout_trace, dtype=float)
    il_arr = np.array(il_trace, dtype=float)
    v_avg = float(np.mean(vout_arr))
    v_ripple = float(np.max(vout_arr) - np.min(vout_arr))
    i_avg = float(np.mean(il_arr))
    i_ripple = float(np.max(il_arr) - np.min(il_arr))
    p_in = p_in_acc / max(1, sample_count)
    p_out = p_out_acc / max(1, sample_count)
    eff = min(99.5, (p_out / max(1e-6, p_in)) * 100.0) if p_in > 1e-6 else 0.0

    ideal_v = (
        vin * duty
        if mode == "buck_converter"
        else (vin / max(0.05, 1.0 - duty) if mode == "boost_converter" else -vin * duty / max(0.05, 1.0 - duty))
    )
    conduction = "DCM" if float(np.min(il_arr)) <= 1e-4 else "CCM"

    return {
        "topology": mode,
        "conduction_mode": conduction,
        "vin_v": round(vin, 3),
        "duty_cycle_pct": round(duty * 100.0, 2),
        "f_sw_hz": fsw,
        "vout_avg_v": round(v_avg, 4),
        "vout_ideal_ccm_v": round(ideal_v, 4),
        "vout_ripple_pp_v": round(v_ripple, 5),
        "il_avg_a": round(i_avg, 4),
        "il_ripple_pp_a": round(i_ripple, 4),
        "p_in_w": round(p_in, 4),
        "p_out_w": round(p_out, 4),
        "efficiency_pct": round(eff, 2),
        "time_s": times,
        "traces": {
            "V_out (V)": vout_trace,
            "I_L (A)": il_trace,
            "PWM Gate (V)": pwm_trace,
        },
    }


def solve_power_electronics_blocks(compiled: CompiledElectricalNetlist) -> Optional[Dict[str, Any]]:
    power_comps = [c for c in compiled.circuit.components if c.type in POWER_BLOCK_TYPES]
    if not power_comps:
        return None

    reports: List[Dict[str, Any]] = []
    for comp in power_comps:
        p = _merged_params(comp)
        if comp.type in ("buck_converter", "boost_converter", "buck_boost_converter"):
            res = _simulate_buck_boost_ode(comp.type, p)
            res["component_id"] = comp.id
            res["label"] = comp.label or comp.id
            reports.append(res)
        elif comp.type == "dc_ac_inverter":
            vdc = max(1.0, float(p.get("vdc_v", 48.0)))
            ma = max(0.05, min(1.2, float(p.get("mod_index", 0.85))))
            fout = max(1.0, float(p.get("f_out_hz", 50.0)))
            fc = max(fout * 5.0, float(p.get("f_carrier_hz", 5000.0)))
            rload = max(0.5, float(p.get("r_load_ohm", 10.0)))
            lf = max(1e-5, float(p.get("l_f_h", 2e-3)))
            cf = max(1e-7, float(p.get("c_f_f", 20e-6)))

            # Simulate 2 fundamental cycles cleanly
            t_stop = 2.0 / fout
            n_pts = 400
            dt = t_stop / n_pts
            il = 0.0
            vc = 0.0
            times: List[float] = []
            v_bridge_list: List[float] = []
            v_out_list: List[float] = []
            for k in range(n_pts):
                t = k * dt
                v_ref = ma * math.sin(2.0 * math.pi * fout * t)
                frac = (t * fc) % 1.0
                tri = 4.0 * frac - 1.0 if frac < 0.5 else 3.0 - 4.0 * frac
                v_bridge = vdc if v_ref >= tri else -vdc
                il = il + ((v_bridge - vc) / lf) * dt
                vc = vc + ((il - vc / rload) / cf) * dt
                times.append(round(t, 6))
                v_bridge_list.append(round(v_bridge, 3))
                v_out_list.append(round(vc, 4))

            v_arr = np.array(v_out_list, dtype=float)
            v_rms = float(np.sqrt(np.mean(v_arr ** 2)))
            p_out = (v_rms ** 2) / rload
            spec = np.fft.rfft(v_arr - np.mean(v_arr))
            mags = np.abs(spec)
            fund = float(np.max(mags[1:])) if len(mags) > 2 else 1.0
            harm_sq = float(np.sum(mags[1:] ** 2)) - fund ** 2
            thd_pct = (math.sqrt(max(0.0, harm_sq)) / max(1e-6, fund)) * 100.0

            reports.append({
                "component_id": comp.id,
                "label": comp.label or comp.id,
                "topology": "spwm_full_bridge_inverter",
                "vdc_v": vdc,
                "vout_rms_v": round(v_rms, 3),
                "vout_peak_v": round(float(np.max(np.abs(v_arr))), 3),
                "fundamental_hz": fout,
                "p_out_w": round(p_out, 3),
                "thd_pct": round(thd_pct, 2),
                "time_s": times,
                "traces": {
                    "V_out_filtered (V)": v_out_list,
                    "V_bridge_PWM (V)": v_bridge_list,
                },
            })
        elif comp.type == "controlled_rectifier":
            vm = max(1.0, float(p.get("v_ac_peak_v", 169.7)))
            freq = max(1.0, float(p.get("freq_hz", 50.0)))
            alpha_deg = max(0.0, min(175.0, float(p.get("firing_angle_deg", 45.0))))
            alpha_rad = math.radians(alpha_deg)
            rload = max(0.5, float(p.get("r_load_ohm", 20.0)))

            n_pts = 300
            t_stop = 2.0 / freq
            times: List[float] = []
            v_ac_list: List[float] = []
            v_dc_list: List[float] = []
            i_load_list: List[float] = []
            for k in range(n_pts):
                t = (k / n_pts) * t_stop
                wt = (2.0 * math.pi * freq * t) % math.pi
                v_ac = vm * math.sin(2.0 * math.pi * freq * t)
                v_load = max(0.0, abs(v_ac) - 1.4) if wt >= alpha_rad else 0.0
                times.append(round(t, 6))
                v_ac_list.append(round(v_ac, 3))
                v_dc_list.append(round(v_load, 3))
                i_load_list.append(round(v_load / rload, 4))

            v_arr = np.array(v_dc_list, dtype=float)
            v_dc_avg = float(np.mean(v_arr))
            v_dc_rms = float(np.sqrt(np.mean(v_arr ** 2)))
            p_dc = v_dc_avg * (v_dc_avg / rload)
            p_ac = (v_dc_rms ** 2) / rload
            ripple_factor = math.sqrt(max(0.0, (v_dc_rms / max(1e-6, v_dc_avg)) ** 2 - 1.0))

            reports.append({
                "component_id": comp.id,
                "label": comp.label or comp.id,
                "topology": "controlled_scr_bridge",
                "firing_angle_deg": alpha_deg,
                "vdc_avg_v": round(v_dc_avg, 3),
                "vdc_rms_v": round(v_dc_rms, 3),
                "theoretical_vdc_v": round((vm / math.pi) * (1.0 + math.cos(alpha_rad)), 3),
                "ripple_factor": round(ripple_factor, 4),
                "p_dc_w": round(p_dc, 3),
                "p_total_w": round(p_ac, 3),
                "time_s": times,
                "traces": {
                    "V_rectified (V)": v_dc_list,
                    "V_AC_input (V)": v_ac_list,
                    "I_load (A)": i_load_list,
                },
            })

    return {
        "support_note": "Switched differential-equation & piecewise-linear power-electronics solver.",
        "converters": reports,
        "primary": reports[0] if reports else None,
    }


def solve_machine_blocks(
    compiled: CompiledElectricalNetlist,
    dc_op: Optional[EEEDcOpResult],
) -> Optional[Dict[str, Any]]:
    mach_comps = [c for c in compiled.circuit.components if c.type in MACHINE_BLOCK_TYPES]
    if not mach_comps:
        return None

    t_load = float(compiled.circuit.sim_settings.load_torque_nm)
    pnm = compiled.pin_node_map

    def _node_v(cid: str, pin: str, fallback: float) -> float:
        if not dc_op:
            return fallback
        nname = pnm.get(_pin_key(cid, pin))
        if nname and nname in dc_op.node_voltages:
            return dc_op.node_voltages[nname]
        return fallback

    machines: List[Dict[str, Any]] = []
    for comp in mach_comps:
        p = _merged_params(comp)
        if comp.type == "dc_motor":
            va = abs(_node_v(comp.id, "va_p", 24.0) - _node_v(comp.id, "va_n", 0.0))
            if va < 0.1:
                va = float(p.get("va_rated_v", 24.0))
            ra = max(0.05, float(p.get("ra_ohm", 1.2)))
            la = max(1e-4, float(p.get("la_h", 0.02)))
            ke = max(0.01, float(p.get("ke_v_rad_s", 0.18)))
            kt = max(0.01, float(p.get("kt_nm_a", 0.18)))
            j = max(1e-5, float(p.get("j_kgm2", 0.005)))
            b = max(1e-5, float(p.get("b_friction", 0.002)))
            # Use modest mechanical load scaled if small DC motor
            tl = min(t_load, (kt * (va / ra)) * 0.6) if t_load > 0 else 0.4

            ia = 0.0
            omega = 0.0
            dt = 0.001
            steps = 500
            times: List[float] = []
            rpm_trace: List[float] = []
            ia_trace: List[float] = []
            torque_trace: List[float] = []

            for k in range(steps + 1):
                eb = ke * omega
                te = kt * ia
                dia = (va - eb - ia * ra) / la
                domega = (te - tl - b * omega) / j
                ia += dia * dt
                omega = max(0.0, omega + domega * dt)
                if k % 5 == 0:
                    times.append(round(k * dt, 4))
                    rpm_trace.append(round(omega * 60.0 / (2.0 * math.pi), 2))
                    ia_trace.append(round(ia, 3))
                    torque_trace.append(round(te, 3))

            p_elec = va * ia
            p_mech = kt * ia * omega
            eff = min(98.0, (p_mech / max(1e-6, p_elec)) * 100.0) if p_elec > 1e-6 else 0.0

            machines.append({
                "component_id": comp.id,
                "label": comp.label or comp.id,
                "machine_type": "dc_motor",
                "armature_voltage_v": round(va, 2),
                "steady_speed_rpm": rpm_trace[-1],
                "steady_current_a": ia_trace[-1],
                "back_emf_v": round(ke * omega, 3),
                "electromagnetic_torque_nm": torque_trace[-1],
                "load_torque_nm": round(tl, 3),
                "input_power_w": round(p_elec, 2),
                "shaft_power_w": round(p_mech, 2),
                "efficiency_pct": round(eff, 2),
                "time_s": times,
                "traces": {"Speed (RPM)": rpm_trace, "Armature Current (A)": ia_trace},
            })

        elif comp.type in ("induction_motor_3ph", "induction_motor_1ph"):
            is_3ph = comp.type == "induction_motor_3ph"
            v_ll = float(p.get("v_line_v", p.get("v_rms_v", 400.0 if is_3ph else 230.0)))
            v_ph = v_ll / math.sqrt(3.0) if is_3ph else v_ll
            f = max(1.0, float(p.get("freq_hz", 50.0)))
            poles = max(2, int(p.get("poles", 4)))
            n_sync = 120.0 * f / poles
            w_sync = 2.0 * math.pi * n_sync / 60.0
            r1 = float(p.get("r1_ohm", 0.6))
            x1 = float(p.get("x1_ohm", 1.1))
            r2 = float(p.get("r2_ohm", 0.5))
            x2 = float(p.get("x2_ohm", 1.1))
            xm = float(p.get("xm_ohm", 32.0))

            # Thevenin stator reduction for Steinmetz circuit
            zm = 1j * xm
            z1 = r1 + 1j * x1
            v_th = abs(v_ph * (zm / (z1 + zm)))
            z_th = (z1 * zm) / (z1 + zm)
            r_th, x_th = z_th.real, z_th.imag

            phases = 3.0 if is_3ph else 1.0
            slips = np.linspace(0.005, 1.0, 100)
            rpm_curve: List[float] = []
            torque_curve: List[float] = []
            best_op: Optional[Dict[str, Any]] = None
            target_t = max(1.0, t_load)

            for s in slips:
                denom = (r_th + r2 / s) ** 2 + (x_th + x2) ** 2
                p_ag = phases * (v_th ** 2) * (r2 / s) / max(1e-9, denom)
                t_em = p_ag / w_sync
                rpm = n_sync * (1.0 - float(s))
                rpm_curve.append(round(rpm, 1))
                torque_curve.append(round(t_em, 3))

                # Compute full stator current & PF
                z_rot = (r2 / float(s)) + 1j * x2
                z_tot = z1 + (zm * z_rot) / (zm + z_rot)
                i_stator = v_ph / z_tot
                pf = math.cos(math.atan2(-i_stator.imag, i_stator.real))
                p_in = phases * v_ph * abs(i_stator) * max(0.0, pf)
                p_mech = p_ag * (1.0 - float(s))
                eff = min(97.0, (p_mech / max(1e-6, p_in)) * 100.0) if p_in > 0 else 0.0

                if best_op is None or abs(t_em - target_t) < abs(best_op["torque_nm"] - target_t):
                    if float(s) < 0.25:
                        best_op = {
                            "slip_pct": round(float(s) * 100.0, 2),
                            "speed_rpm": round(rpm, 1),
                            "torque_nm": round(t_em, 2),
                            "stator_current_a": round(abs(i_stator), 2),
                            "power_factor": round(max(0.0, pf), 3),
                            "input_power_w": round(p_in, 1),
                            "shaft_power_w": round(p_mech, 1),
                            "efficiency_pct": round(eff, 2),
                        }

            machines.append({
                "component_id": comp.id,
                "label": comp.label or comp.id,
                "machine_type": comp.type,
                "sync_speed_rpm": round(n_sync, 1),
                "starting_torque_nm": torque_curve[-1],
                "breakdown_torque_nm": max(torque_curve),
                "operating_point": best_op,
                "curve_rpm": rpm_curve,
                "curve_torque_nm": torque_curve,
            })

        elif comp.type in ("transformer_1ph", "transformer_3ph"):
            kva = float(p.get("kva_rating", 2.0 if comp.type == "transformer_1ph" else 15.0))
            p_core = float(p.get("core_loss_w", 15.0))
            r_eq = float(p.get("r_eq_ohm", 0.4))
            v_sec = 230.0 * float(p.get("turns_ratio", 0.2)) if comp.type == "transformer_1ph" else float(p.get("v_line_pri_v", 400.0)) * float(p.get("turns_ratio", 0.5))
            i_rated = (kva * 1000.0) / max(10.0, v_sec)
            p_cu_full = (i_rated ** 2) * r_eq * (0.2 if comp.type == "transformer_1ph" else 0.05)
            p_out = kva * 1000.0 * 0.85  # 0.85 PF load
            eff = (p_out / (p_out + p_core + p_cu_full)) * 100.0
            machines.append({
                "component_id": comp.id,
                "label": comp.label or comp.id,
                "machine_type": comp.type,
                "secondary_voltage_v": round(v_sec, 2),
                "full_load_output_w": round(p_out, 1),
                "core_loss_w": round(p_core, 2),
                "copper_loss_w": round(p_cu_full, 2),
                "efficiency_pct": round(eff, 2),
            })

        else:
            # Synchronous / Stepper / Servo / BLDC / DC Generator
            machines.append({
                "component_id": comp.id,
                "label": comp.label or comp.id,
                "machine_type": comp.type,
                "params": p,
                "summary": _summarize_specialty_machine(comp.type, p, t_load),
            })

    return {
        "support_note": (
            "Educational approximation models (steady-state Steinmetz / coupled ODE electromechanical equations). "
            "Not intended for industrial thermal/insulation rating certification."
        ),
        "machines": machines,
        "primary": machines[0] if machines else None,
    }


def _summarize_specialty_machine(mtype: str, p: Dict[str, Any], t_load: float) -> Dict[str, Any]:
    if mtype == "dc_generator":
        rpm = float(p.get("speed_rpm", 1500.0))
        ke = float(p.get("ke_v_rad_s", 0.15))
        ra = float(p.get("ra_ohm", 0.8))
        eg = ke * (2.0 * math.pi * rpm / 60.0)
        ia = 5.0
        vt = max(0.0, eg - ia * ra)
        return {"generated_emf_v": round(eg, 2), "terminal_voltage_5a_v": round(vt, 2)}
    if mtype in ("synchronous_motor", "synchronous_generator"):
        v_ll = float(p.get("v_line_v", 400.0))
        v_ph = v_ll / math.sqrt(3.0)
        ef = float(p.get("ef_v", p.get("excitation_v", 240.0)))
        xs = max(0.1, float(p.get("xs_ohm", 3.5)))
        f = float(p.get("freq_hz", 50.0))
        poles = int(p.get("poles", 4))
        n_sync = 120.0 * f / poles
        delta_deg = 25.0
        p_total = 3.0 * (v_ph * ef / xs) * math.sin(math.radians(delta_deg))
        return {"sync_speed_rpm": round(n_sync, 1), "power_at_25deg_w": round(p_total, 1)}
    if mtype == "stepper_motor":
        ang = float(p.get("step_angle_deg", 1.8))
        rate = float(p.get("step_rate_hz", 200.0))
        rpm = (rate * ang / 360.0) * 60.0
        return {"speed_rpm": round(rpm, 2), "holding_torque_nm": float(p.get("holding_torque_nm", 0.45))}
    if mtype == "bldc_motor":
        kv = float(p.get("kv_rpm_v", 900.0))
        vdc = float(p.get("v_dc_v", 24.0))
        duty = float(p.get("pwm_duty_pct", 80.0)) / 100.0
        v_eff = vdc * duty
        rpm_nl = kv * v_eff
        return {"effective_voltage_v": round(v_eff, 2), "no_load_rpm": round(rpm_nl, 1)}
    # servo_motor
    target = float(p.get("target_deg", 90.0))
    return {"target_angle_deg": target, "settling_mode": "closed_loop_PD"}


def solve_digital_sequential_blocks(compiled: CompiledElectricalNetlist) -> Optional[Dict[str, Any]]:
    """Cycle-by-cycle mixed combinational & sequential digital waveform simulator."""
    dig_comps = [c for c in compiled.circuit.components if c.type in DIGITAL_ONLY_TYPES]
    if not dig_comps:
        return None

    pnm = compiled.pin_node_map
    cycles = max(4, min(32, int(compiled.circuit.sim_settings.clock_cycles)))
    half_steps = cycles * 2

    # Initialize flip-flop / counter / register state
    ff_state: Dict[str, int] = {}
    sr_reg: Dict[str, List[int]] = {}
    for c in dig_comps:
        p = _merged_params(c)
        ff_state[c.id] = int(p.get("init_q", p.get("init_count", p.get("stored", 0))))
        sr_reg[c.id] = [0, 0, 0, 0]

    net_vals: Dict[str, int] = {}
    waveforms: Dict[str, List[int]] = {}
    prev_clks: Dict[str, int] = {}

    wired_pins = {
        _pin_key(w.source_component, w.source_pin) for w in compiled.circuit.wires
    } | {
        _pin_key(w.target_component, w.target_pin) for w in compiled.circuit.wires
    }

    def _get(cid: str, pin: str) -> int:
        n = pnm.get(_pin_key(cid, pin))
        return int(net_vals.get(n, 0)) if n else 0

    def _set(cid: str, pin: str, val: int) -> None:
        n = pnm.get(_pin_key(cid, pin))
        if n and n != "0":
            net_vals[n] = 1 if val else 0

    seq_types = {"d_flipflop", "jk_flipflop", "sr_flipflop", "t_flipflop", "counter_4bit", "shift_register_4bit", "ram_cell"}
    seven_seg_digits: List[str] = []

    for h in range(half_steps):
        clk_val = 1 if (h % 2 == 1) else 0

        # Step 1: Set independent digital drivers
        for c in dig_comps:
            p = _merged_params(c)
            if c.type == "clock_generator":
                _set(c.id, "clk", clk_val)
            elif c.type == "digital_switch":
                _set(c.id, "out", int(bool(p.get("value", 1))))

        # Step 2: Update edge-triggered sequential states BEFORE combinational propagation
        for c in dig_comps:
            if c.type not in seq_types:
                continue
            clk_in = _get(c.id, "clk")
            rising = (clk_in == 1 and prev_clks.get(c.id, 0) == 0)
            prev_clks[c.id] = clk_in
            if rising:
                if c.type == "d_flipflop":
                    ff_state[c.id] = _get(c.id, "d")
                elif c.type == "jk_flipflop":
                    j, k = _get(c.id, "j"), _get(c.id, "k")
                    if j == 0 and k == 1:
                        ff_state[c.id] = 0
                    elif j == 1 and k == 0:
                        ff_state[c.id] = 1
                    elif j == 1 and k == 1:
                        ff_state[c.id] = 1 - ff_state[c.id]
                elif c.type == "sr_flipflop":
                    s, r = _get(c.id, "s"), _get(c.id, "r")
                    if s == 1 and r == 0:
                        ff_state[c.id] = 1
                    elif s == 0 and r == 1:
                        ff_state[c.id] = 0
                elif c.type == "t_flipflop":
                    if _get(c.id, "t") == 1:
                        ff_state[c.id] = 1 - ff_state[c.id]
                elif c.type == "counter_4bit":
                    rst_val = _get(c.id, "rst") if _pin_key(c.id, "rst") in wired_pins else 0
                    if rst_val == 1:
                        ff_state[c.id] = 0
                    else:
                        en = _get(c.id, "en") if _pin_key(c.id, "en") in wired_pins else 1
                        if en:
                            ff_state[c.id] = (ff_state[c.id] + 1) % 16
                elif c.type == "shift_register_4bit":
                    din = _get(c.id, "din")
                    sr_reg[c.id] = [din] + sr_reg[c.id][:3]
                elif c.type == "ram_cell":
                    if _get(c.id, "we") == 1:
                        ff_state[c.id] = _get(c.id, "d0")

        # Step 3: Drive sequential outputs + iterate combinational components
        for _pass in range(len(dig_comps) + 2):
            for c in dig_comps:
                p = _merged_params(c)
                if c.type in ("d_flipflop", "jk_flipflop", "sr_flipflop", "t_flipflop"):
                    q = ff_state[c.id]
                    _set(c.id, "q", q)
                    _set(c.id, "qn", 1 - q)
                elif c.type == "d_latch":
                    if _get(c.id, "en") == 1:
                        ff_state[c.id] = _get(c.id, "d")
                    _set(c.id, "q", ff_state[c.id])
                    _set(c.id, "qn", 1 - ff_state[c.id])
                elif c.type == "counter_4bit":
                    cnt = ff_state[c.id]
                    _set(c.id, "q0", cnt & 1)
                    _set(c.id, "q1", (cnt >> 1) & 1)
                    _set(c.id, "q2", (cnt >> 2) & 1)
                    _set(c.id, "q3", (cnt >> 3) & 1)
                elif c.type == "shift_register_4bit":
                    bits = sr_reg[c.id]
                    for bi in range(4):
                        _set(c.id, f"q{bi}", bits[bi])
                elif c.type == "ram_cell":
                    _set(c.id, "q0", ff_state[c.id])
                elif c.type == "logic_gate":
                    gtype = str(p.get("gate_type", "AND")).upper()
                    a, b = _get(c.id, "a"), _get(c.id, "b")
                    if gtype == "NOT":
                        y = 1 - a
                    elif gtype in ("BUF", "BUFFER"):
                        y = a
                    elif gtype == "AND":
                        y = a & b
                    elif gtype == "OR":
                        y = a | b
                    elif gtype == "NAND":
                        y = 1 - (a & b)
                    elif gtype == "NOR":
                        y = 1 - (a | b)
                    elif gtype == "XOR":
                        y = a ^ b
                    elif gtype == "XNOR":
                        y = 1 - (a ^ b)
                    else:
                        y = a & b
                    _set(c.id, "y", y)
                elif c.type == "half_adder":
                    a, b = _get(c.id, "a"), _get(c.id, "b")
                    _set(c.id, "sum", a ^ b)
                    _set(c.id, "carry", a & b)
                elif c.type == "full_adder":
                    a, b, cin = _get(c.id, "a"), _get(c.id, "b"), _get(c.id, "cin")
                    _set(c.id, "sum", a ^ b ^ cin)
                    _set(c.id, "cout", (a & b) | (cin & (a ^ b)))
                elif c.type == "mux_2to1":
                    _set(c.id, "y", _get(c.id, "d1") if _get(c.id, "sel") else _get(c.id, "d0"))
                elif c.type == "demux_1to2":
                    inp, sel = _get(c.id, "in"), _get(c.id, "sel")
                    _set(c.id, "y0", inp if sel == 0 else 0)
                    _set(c.id, "y1", inp if sel == 1 else 0)
                elif c.type == "encoder_4to2":
                    ins = [_get(c.id, f"i{i}") for i in range(4)]
                    idx_hi = max((i for i, v in enumerate(ins) if v == 1), default=0)
                    _set(c.id, "y0", idx_hi & 1)
                    _set(c.id, "y1", (idx_hi >> 1) & 1)
                elif c.type == "decoder_2to4":
                    addr = _get(c.id, "a0") + (_get(c.id, "a1") << 1)
                    for i in range(4):
                        _set(c.id, f"y{i}", 1 if i == addr else 0)

        # Record signals for this half-cycle
        for c in dig_comps:
            lbl = c.label or c.id
            if c.type == "clock_generator":
                waveforms.setdefault(f"{lbl}.CLK", []).append(_get(c.id, "clk"))
            elif c.type == "digital_switch":
                waveforms.setdefault(f"{lbl}.OUT", []).append(_get(c.id, "out"))
            elif c.type == "digital_led":
                waveforms.setdefault(f"{lbl}.IN", []).append(_get(c.id, "in"))
            elif c.type == "seven_segment" and clk_val == 1:
                val = _get(c.id, "d0") + (_get(c.id, "d1") << 1) + (_get(c.id, "d2") << 2) + (_get(c.id, "d3") << 3)
                seven_seg_digits.append(format(val, "X"))
            elif c.type in ("d_flipflop", "jk_flipflop", "sr_flipflop", "t_flipflop", "d_latch"):
                waveforms.setdefault(f"{lbl}.Q", []).append(_get(c.id, "q"))
            elif c.type in ("counter_4bit", "shift_register_4bit"):
                for bi in range(4):
                    waveforms.setdefault(f"{lbl}.Q{bi}", []).append(_get(c.id, f"q{bi}"))
            elif c.type == "logic_gate":
                waveforms.setdefault(f"{lbl}.Y", []).append(_get(c.id, "y"))
            elif c.type in ("half_adder", "full_adder"):
                waveforms.setdefault(f"{lbl}.SUM", []).append(_get(c.id, "sum"))

    return {
        "cycles": cycles,
        "half_cycles": half_steps,
        "final_states": ff_state,
        "seven_segment_history": seven_seg_digits[-8:],
        "waveforms": waveforms,
    }
