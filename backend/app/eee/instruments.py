from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

import numpy as np

from app.eee.mna_solver import _expand_circuit_to_elements, _solve_operating_state
from app.eee.validator import CompiledElectricalNetlist, _merged_params, _pin_key
from app.schemas.eee import (
    EEEAcSweepResult,
    EEEDcOpResult,
    EEEInstrumentReadout,
    EEEOscilloscopeStats,
    EEETransientResult,
)


def _compute_wave_stats(
    trace_name: str, time_s: List[float], values: List[float]
) -> EEEOscilloscopeStats:
    if len(values) < 2 or len(time_s) < 2:
        return EEEOscilloscopeStats(trace_name=trace_name)
    arr = np.array(values, dtype=float)
    v_min = float(np.min(arr))
    v_max = float(np.max(arr))
    v_pp = v_max - v_min
    v_avg = float(np.mean(arr))
    v_rms = float(np.sqrt(np.mean(arr ** 2)))

    # Estimate frequency by rising mid-level crossings
    mid = v_avg
    crossings: List[float] = []
    for i in range(1, len(arr)):
        if arr[i - 1] < mid <= arr[i]:
            crossings.append(time_s[i])
    freq_hz = 0.0
    period_s = 0.0
    if len(crossings) >= 2:
        periods = [crossings[i] - crossings[i - 1] for i in range(1, len(crossings))]
        period_s = float(np.mean(periods))
        if period_s > 0:
            freq_hz = 1.0 / period_s

    thd_pct = 0.0
    if len(arr) >= 16:
        spec = np.fft.rfft(arr - v_avg)
        mags = np.abs(spec)
        if len(mags) > 2:
            fund_idx = int(np.argmax(mags[1:])) + 1
            fund = float(mags[fund_idx])
            if fund > 1e-6:
                harm_sq = float(np.sum(mags[1:] ** 2)) - fund ** 2
                thd_pct = (math.sqrt(max(0.0, harm_sq)) / fund) * 100.0

    return EEEOscilloscopeStats(
        trace_name=trace_name,
        v_pp=round(v_pp, 5),
        v_rms=round(v_rms, 5),
        v_avg=round(v_avg, 5),
        v_min=round(v_min, 5),
        v_max=round(v_max, 5),
        frequency_hz=round(freq_hz, 2),
        period_s=round(period_s, 7),
        thd_pct=round(thd_pct, 2),
    )


def _measure_ohmmeter_resistance(
    compiled: CompiledElectricalNetlist, comp_id: str
) -> Optional[float]:
    """Compute exact DC Thévenin equivalent resistance between Ohmmeter probes."""
    elements, non_ref_nodes, _ = _expand_circuit_to_elements(compiled)
    if not elements or not non_ref_nodes:
        return None
    pnm = compiled.pin_node_map
    np_name = pnm.get(_pin_key(comp_id, "p"), "0")
    nn_name = pnm.get(_pin_key(comp_id, "n"), "0")
    if np_name == nn_name:
        return 0.0

    # Zero all independent V/I sources and inject 1mA test current into np -> out of nn
    overrides: Dict[str, Dict[str, Any]] = {}
    for el in elements:
        if el.kind == "V":
            overrides[el.cid] = {"voltage_v": 0.0, "dc_offset_v": 0.0, "v_low_v": 0.0, "v_high_v": 0.0}
        elif el.kind == "I":
            overrides[el.cid] = {"current_a": 0.0, "dc_offset_a": 0.0}

    from app.eee.mna_solver import _InternalElement

    i_test = 0.001
    test_el = _InternalElement(
        kind="I",
        cid="_ohm_test_src",
        comp_type="dc_current",
        label="OHM_TEST",
        nodes={"p": np_name, "n": nn_name},
        params={"current_a": i_test},
    )
    x, node_idx, _, _, _ = _solve_operating_state(
        elements + [test_el], non_ref_nodes, override_params=overrides
    )
    vp = float(x[node_idx[np_name]]) if np_name in node_idx else 0.0
    vn = float(x[node_idx[nn_name]]) if nn_name in node_idx else 0.0
    r_th = abs(vp - vn) / i_test
    return round(min(1e9, r_th), 3)


def evaluate_instruments(
    compiled: CompiledElectricalNetlist,
    dc_op: Optional[EEEDcOpResult],
    ac_sweep: Optional[EEEAcSweepResult],
    transient: Optional[EEETransientResult],
    digital_seq: Optional[Dict[str, Any]],
) -> List[EEEInstrumentReadout]:
    readouts: List[EEEInstrumentReadout] = []
    pnm = compiled.pin_node_map

    def _dc_v(cid: str, pin: str) -> float:
        if not dc_op:
            return 0.0
        n = pnm.get(_pin_key(cid, pin), "0")
        return dc_op.node_voltages.get(n, 0.0)

    def _tr_diff(cid: str, p1: str, p2: str) -> List[float]:
        if not transient:
            return []
        n1 = pnm.get(_pin_key(cid, p1), "0")
        n2 = pnm.get(_pin_key(cid, p2), "0")
        v1 = transient.node_voltages.get(n1, [0.0] * len(transient.time_s))
        v2 = transient.node_voltages.get(n2, [0.0] * len(transient.time_s))
        return [a - b for a, b in zip(v1, v2)]

    for comp in compiled.circuit.components:
        p = _merged_params(comp)
        lbl = comp.label or comp.id

        if comp.type in ("voltmeter", "digital_multimeter", "analog_multimeter"):
            v_dc = _dc_v(comp.id, "p") - _dc_v(comp.id, "n")
            diff_tr = _tr_diff(comp.id, "p", "n")
            stats = _compute_wave_stats(lbl, transient.time_s, diff_tr) if (transient and diff_tr) else None
            mode = str(p.get("mode", "dc_v"))
            if mode == "ac_v" and stats:
                val_str = f"{stats.v_rms:.4f}"
                unit = "V RMS"
            else:
                val_str = f"{v_dc:.4f}"
                unit = "V DC"
            readouts.append(
                EEEInstrumentReadout(
                    instrument_id=comp.id,
                    instrument_type=comp.type,
                    label=lbl,
                    mode=mode,
                    primary_value=val_str,
                    unit=unit,
                    metrics={
                        "dc_voltage_v": round(v_dc, 5),
                        "rms_voltage_v": stats.v_rms if stats else round(abs(v_dc), 5),
                        "vpp_v": stats.v_pp if stats else 0.0,
                    },
                )
            )
        elif comp.type == "ammeter":
            tele = next((c for c in (dc_op.components if dc_op else []) if c.component_id == comp.id), None)
            cur = tele.current_a if tele else 0.0
            readouts.append(
                EEEInstrumentReadout(
                    instrument_id=comp.id,
                    instrument_type="ammeter",
                    label=lbl,
                    mode="dc_current",
                    primary_value=f"{cur:.5f}",
                    unit="A",
                    metrics={
                        "current_a": cur,
                        "current_ma": round(cur * 1000.0, 3),
                        "conventional_dir": tele.conventional_current_dir if tele else "",
                        "electron_flow_dir": tele.electron_flow_dir if tele else "",
                    },
                )
            )
        elif comp.type == "ohmmeter":
            r_eq = _measure_ohmmeter_resistance(compiled, comp.id)
            readouts.append(
                EEEInstrumentReadout(
                    instrument_id=comp.id,
                    instrument_type="ohmmeter",
                    label=lbl,
                    mode="thevenin_resistance",
                    primary_value=f"{r_eq:.2f}" if r_eq is not None else "OL",
                    unit="Ω",
                    metrics={"equivalent_resistance_ohm": r_eq},
                )
            )
        elif comp.type == "oscilloscope":
            stats_list: List[EEEOscilloscopeStats] = []
            if transient:
                ch1_tr = _tr_diff(comp.id, "ch1", "gnd")
                ch2_tr = _tr_diff(comp.id, "ch2", "gnd")
                if ch1_tr:
                    stats_list.append(_compute_wave_stats(f"{lbl}.CH1", transient.time_s, ch1_tr))
                if ch2_tr:
                    stats_list.append(_compute_wave_stats(f"{lbl}.CH2", transient.time_s, ch2_tr))
            primary_vpp = stats_list[0].v_pp if stats_list else 0.0
            readouts.append(
                EEEInstrumentReadout(
                    instrument_id=comp.id,
                    instrument_type="oscilloscope",
                    label=lbl,
                    mode="2ch_time_domain",
                    primary_value=f"{primary_vpp:.3f} Vpp",
                    unit=f"@ {stats_list[0].frequency_hz:.1f} Hz" if stats_list and stats_list[0].frequency_hz > 0 else "DC/Step",
                    oscilloscope_stats=stats_list,
                )
            )
        elif comp.type == "wattmeter":
            v_w = _dc_v(comp.id, "v_p") - _dc_v(comp.id, "v_n")
            tele = next((c for c in (dc_op.components if dc_op else []) if c.component_id == comp.id), None)
            i_w = tele.current_a if tele else 0.0
            p_dc = v_w * i_w
            p_tr_avg = p_dc
            if transient and (comp.label or comp.id) in transient.component_currents:
                i_arr = transient.component_currents[comp.label or comp.id]
                v_arr = _tr_diff(comp.id, "v_p", "v_n")
                if len(i_arr) == len(v_arr) and len(i_arr) > 0:
                    p_tr_avg = float(np.mean(np.array(i_arr) * np.array(v_arr)))
            readouts.append(
                EEEInstrumentReadout(
                    instrument_id=comp.id,
                    instrument_type="wattmeter",
                    label=lbl,
                    mode="real_power",
                    primary_value=f"{p_tr_avg:.4f}",
                    unit="W",
                    metrics={"dc_power_w": round(p_dc, 5), "avg_power_w": round(p_tr_avg, 5)},
                )
            )
        elif comp.type == "energy_meter":
            v_dc = _dc_v(comp.id, "v_p") - _dc_v(comp.id, "v_n")
            p_est = (dc_op.total_power_supplied_w if dc_op else 0.0)
            hrs = float(p.get("interval_hours", 1.0))
            wh = p_est * hrs
            readouts.append(
                EEEInstrumentReadout(
                    instrument_id=comp.id,
                    instrument_type="energy_meter",
                    label=lbl,
                    mode="energy_wh",
                    primary_value=f"{wh:.3f}",
                    unit="Wh",
                    metrics={"sense_voltage_v": round(v_dc, 3), "projected_wh": round(wh, 4)},
                )
            )
        elif comp.type == "frequency_counter":
            tr = _tr_diff(comp.id, "p", "n") if transient else []
            st = _compute_wave_stats(lbl, transient.time_s, tr) if (transient and tr) else None
            freq = st.frequency_hz if st else 0.0
            readouts.append(
                EEEInstrumentReadout(
                    instrument_id=comp.id,
                    instrument_type="frequency_counter",
                    label=lbl,
                    mode="freq_hz",
                    primary_value=f"{freq:.2f}",
                    unit="Hz",
                    metrics={"period_ms": round(st.period_s * 1000.0, 4) if st else 0.0},
                )
            )
        elif comp.type == "lcr_meter":
            f_test = float(p.get("test_freq_hz", 1000.0))
            z_mag = 0.0
            phase = 0.0
            if ac_sweep and ac_sweep.frequencies_hz:
                idx = min(
                    range(len(ac_sweep.frequencies_hz)),
                    key=lambda i: abs(ac_sweep.frequencies_hz[i] - f_test),
                )
                z_mag = ac_sweep.input_impedance_ohm[idx]
                phase = ac_sweep.phase_deg[idx]
            readouts.append(
                EEEInstrumentReadout(
                    instrument_id=comp.id,
                    instrument_type="lcr_meter",
                    label=lbl,
                    mode=f"@ {f_test} Hz",
                    primary_value=f"{z_mag:.2f}",
                    unit="Ω |Z|",
                    metrics={"impedance_ohm": z_mag, "phase_deg": phase},
                )
            )
        elif comp.type == "power_factor_meter":
            phase = ac_sweep.phase_deg[0] if (ac_sweep and ac_sweep.phase_deg) else 0.0
            pf = math.cos(math.radians(phase))
            readouts.append(
                EEEInstrumentReadout(
                    instrument_id=comp.id,
                    instrument_type="power_factor_meter",
                    label=lbl,
                    mode="displacement_pf",
                    primary_value=f"{abs(pf):.3f}",
                    unit="PF",
                    metrics={"phase_deg": phase},
                )
            )
        elif comp.type == "logic_analyzer":
            channels = len(digital_seq.get("waveforms", {})) if digital_seq else 0
            readouts.append(
                EEEInstrumentReadout(
                    instrument_id=comp.id,
                    instrument_type="logic_analyzer",
                    label=lbl,
                    mode="digital_timing",
                    primary_value=f"{channels} ch",
                    unit="traces active",
                    metrics={"cycles": digital_seq.get("cycles", 0) if digital_seq else 0},
                )
            )

    return readouts
