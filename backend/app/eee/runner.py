from __future__ import annotations

import time
from typing import Any, Dict, Optional

from app.eee.instruments import evaluate_instruments
from app.eee.mna_solver import (
    compute_advanced_analysis,
    solve_ac_sweep,
    solve_dc_op,
    solve_dc_sweep,
    solve_transient,
)
from app.eee.pattern_recognizer import detect_circuit_topologies
from app.eee.power_machines_digital import (
    MACHINE_BLOCK_TYPES,
    POWER_BLOCK_TYPES,
    solve_digital_sequential_blocks,
    solve_machine_blocks,
    solve_power_electronics_blocks,
)
from app.eee.validator import DIGITAL_ONLY_TYPES, validate_and_compile_eee_circuit
from app.schemas.eee import (
    EEECircuitDefinition,
    EEESimulationResponse,
    EEEValidationIssue,
)


def run_eee_simulation(circuit: EEECircuitDefinition) -> EEESimulationResponse:
    """Validate and run requested EEE analysis modes with authentic numerical solvers."""
    t0 = time.perf_counter()
    compiled = validate_and_compile_eee_circuit(circuit)
    mode = circuit.sim_settings.mode

    has_electrical = any(
        c.type not in POWER_BLOCK_TYPES
        and c.type not in MACHINE_BLOCK_TYPES
        and c.type not in DIGITAL_ONLY_TYPES
        and c.type != "ground"
        for c in circuit.components
    )
    has_power = any(c.type in POWER_BLOCK_TYPES for c in circuit.components)
    has_machine = any(c.type in MACHINE_BLOCK_TYPES for c in circuit.components)
    has_digital = any(c.type in DIGITAL_ONLY_TYPES for c in circuit.components)

    dc_op = None
    dc_sweep = None
    ac_sweep = None
    transient = None
    power_res: Optional[Dict[str, Any]] = None
    machine_res: Optional[Dict[str, Any]] = None
    digital_res: Optional[Dict[str, Any]] = None

    if compiled.validation.is_valid and has_electrical:
        if mode in ("dc_op", "dc_sweep", "ac_sweep", "transient", "all"):
            dc_op = solve_dc_op(compiled)
        if mode in ("dc_sweep", "all") and circuit.sim_settings.sweep_component_id:
            dc_sweep = solve_dc_sweep(compiled)
        elif mode == "dc_sweep":
            dc_sweep = solve_dc_sweep(compiled)
        if mode in ("ac_sweep", "all"):
            ac_sweep = solve_ac_sweep(compiled)
        if mode in ("transient", "all"):
            transient = solve_transient(compiled)

        # Propagate overload / reverse-polarity warnings directly into validation panel
        if dc_op:
            for tele in dc_op.components:
                if tele.overloaded and tele.limit_warning:
                    compiled.validation.issues.append(
                        EEEValidationIssue(
                            severity="warning",
                            code="COMPONENT_OVERLOAD",
                            component_id=tele.component_id,
                            message=f"{tele.label}: {tele.limit_warning}",
                            suggestion="Increase component power/voltage/current rating or add current-limiting resistance.",
                        )
                    )
                if tele.operating_region == "blown":
                    compiled.validation.issues.append(
                        EEEValidationIssue(
                            severity="error",
                            code="FUSE_BLOWN",
                            component_id=tele.component_id,
                            message=f"Fuse '{tele.label}' exceeded rated current ({abs(tele.current_a):.3f}A).",
                            suggestion="Reduce load current or increase fuse rating.",
                        )
                    )

    if has_power and mode in ("power_electronics", "transient", "all"):
        power_res = solve_power_electronics_blocks(compiled)

    if has_machine and mode in ("machine", "transient", "all"):
        machine_res = solve_machine_blocks(compiled, dc_op)

    if has_digital and mode in ("digital_sequential", "transient", "all"):
        digital_res = solve_digital_sequential_blocks(compiled)

    instruments = evaluate_instruments(compiled, dc_op, ac_sweep, transient, digital_res)
    auto_topology = detect_circuit_topologies(compiled, dc_op, ac_sweep, power_res, machine_res)
    advanced = (
        compute_advanced_analysis(compiled, dc_op, ac_sweep, transient)
        if circuit.sim_settings.include_advanced_analysis and compiled.validation.is_valid
        else None
    )

    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)
    return EEESimulationResponse(
        validation=compiled.validation,
        spice_netlist=compiled.spice_netlist,
        dc_op=dc_op,
        dc_sweep=dc_sweep,
        ac_sweep=ac_sweep,
        transient=transient,
        power_electronics=power_res,
        machine_analysis=machine_res,
        digital_sequential=digital_res,
        instruments=instruments,
        auto_topology=auto_topology,
        advanced_analysis=advanced,
        execution_time_ms=elapsed_ms,
    )
