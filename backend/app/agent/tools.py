from __future__ import annotations

import json
import math
import time
import uuid
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.agent.providers.base import LLMToolDefinition
from app.core.exceptions import LogicDetectiveError, ResourceNotFoundError
from app.eee.catalog import EEE_CATALOG, EEE_CATALOG_MAP
from app.eee.curriculum import EEE_CURRICULUM_EXPERIMENTS
from app.eee.runner import run_eee_simulation
from app.eee.validator import validate_and_compile_eee_circuit
from app.engine.fault_simulator import run_fault_simulation
from app.engine.simplifier import check_equivalence, simplify_circuit
from app.engine.simulator import (
    generate_truth_table,
    simulate_vectors,
    verify_against_specification,
)
from app.engine.test_generator import generate_test_vectors
from app.engine.timing import analyze_timing
from app.engine.validator import compile_circuit_or_raise, validate_circuit
from app.models.agent import (
    AgentConversation,
    AgentExecutionLog,
    AgentMemory,
    AgentSettings,
)
from app.models.circuit import Circuit
from app.models.eee import EEECircuit
from app.models.report import ReportRecord
from app.models.user import User
from app.models.verification_run import VerificationRun
from app.schemas.agent import AgentUIContext
from app.schemas.circuit import CircuitCreate, CircuitDefinition, CircuitUpdate
from app.schemas.eee import EEECircuitDefinition
from app.schemas.report import PDFReportRequest
from app.schemas.testing import FaultModelType, TestGenStrategy
from app.services import analytics_service, circuit_service, report_service

DESTRUCTIVE_TOOLS = {"delete_circuit", "clear_agent_data"}

_SENSITIVE_KEY_MARKERS = ("password", "secret", "api_key", "access_token", "refresh_token", "jwt")


def sanitize_args_for_log(args: Dict[str, Any]) -> Dict[str, Any]:
    """Redact sensitive credential fields before persisting execution logs."""
    cleaned: Dict[str, Any] = {}
    for k, v in args.items():
        lower_k = k.lower()
        if any(marker in lower_k for marker in _SENSITIVE_KEY_MARKERS):
            cleaned[k] = "[REDACTED]"
        elif isinstance(v, dict):
            cleaned[k] = sanitize_args_for_log(v)
        else:
            cleaned[k] = v
    return cleaned


def get_or_create_agent_settings(db: Session, user_id: str) -> AgentSettings:
    """Return user's AgentSettings row, creating defaults ('Nova') on first access."""
    settings_row = (
        db.query(AgentSettings).filter(AgentSettings.user_id == user_id).first()
    )
    if settings_row is None:
        settings_row = AgentSettings(user_id=user_id, agent_name="Nova")
        db.add(settings_row)
        db.commit()
        db.refresh(settings_row)
    return settings_row


def _resolve_owned_circuit(
    db: Session,
    user_id: str,
    *,
    circuit_id: Optional[str] = None,
    circuit_name: Optional[str] = None,
    fallback_circuit_id: Optional[str] = None,
) -> Circuit:
    if circuit_id and circuit_id.strip():
        return circuit_service.get_owned_circuit(db, circuit_id.strip(), user_id)

    if circuit_name and circuit_name.strip():
        needle = circuit_name.strip()
        _, candidates = circuit_service.list_circuits(
            db, owner_id=user_id, limit=50, search=needle
        )
        exact = [c for c in candidates if c.name.lower() == needle.lower()]
        if len(exact) == 1:
            return exact[0]
        if len(candidates) == 1:
            return candidates[0]
        if len(candidates) > 1:
            names = ", ".join(f"{c.name} ({c.id})" for c in candidates[:5])
            raise LogicDetectiveError(
                f"Multiple circuits match '{needle}': {names}. Please specify the exact circuit name or ID."
            )
        raise ResourceNotFoundError("Circuit", needle)

    if fallback_circuit_id and fallback_circuit_id.strip():
        return circuit_service.get_owned_circuit(
            db, fallback_circuit_id.strip(), user_id
        )

    raise LogicDetectiveError(
        "No circuit specified. Provide circuit_name or circuit_id, or open a circuit in the Designer first."
    )


TOOL_DEFINITIONS: List[LLMToolDefinition] = [
    LLMToolDefinition(
        name="navigate_page",
        description="Navigate the website UI to a specific page or open a specific circuit in the visual designer.",
        parameters={
            "type": "object",
            "properties": {
                "page": {
                    "type": "string",
                    "enum": [
                        "landing",
                        "dashboard",
                        "designer",
                        "analytics",
                        "history",
                        "profile",
                        "agent_settings",
                        "eee_lab",
                        "eee_learning",
                    ],
                    "description": "Target page route.",
                },
                "circuit_id": {
                    "type": "string",
                    "description": "Optional circuit ID when opening 'designer' or 'eee_lab'.",
                },
                "circuit_name": {
                    "type": "string",
                    "description": "Optional circuit name when opening 'designer' or 'eee_lab'.",
                },
            },
            "required": ["page"],
        },
    ),
    LLMToolDefinition(
        name="control_ui",
        description="Operate website UI tabs, modals, React Flow canvas controls, EEE analysis tabs, history filters, dashboard search, theme (dark/light), or mobile navigation drawer.",
        parameters={
            "type": "object",
            "properties": {
                "workbench_tab": {
                    "type": "string",
                    "enum": ["simulate", "truth_table", "verify", "faults", "optimize", "timing"],
                    "description": "Switch active tab in Digital Logic Designer Workbench.",
                },
                "eee_tab": {
                    "type": "string",
                    "enum": ["oscilloscope", "dc", "ac", "power_machine", "topology", "diagnostics"],
                    "description": "Switch active analysis tab in EEE Virtual Lab.",
                },
                "history_status": {
                    "type": "string",
                    "enum": ["all", "passed", "failed"],
                    "description": "Filter runs shown on the Verification History page.",
                },
                "history_run_type": {
                    "type": "string",
                    "enum": ["", "simulation", "truth_table", "automated_verification", "equivalence_check", "fault_simulation", "test_vector_generation", "boolean_simplification"],
                    "description": "Filter operation type on the Verification History page.",
                },
                "dashboard_search": {
                    "type": "string",
                    "description": "Search query to filter circuits on Dashboard.",
                },
                "flow_mode": {
                    "type": "string",
                    "enum": ["conventional", "electron", "toggle"],
                    "description": "Switch EEE current visualization mode.",
                },
                "modal_action": {
                    "type": "string",
                    "enum": [
                        "open_json_modal",
                        "close_json_modal",
                        "open_import_modal",
                        "close_import_modal",
                    ],
                },
                "canvas_action": {
                    "type": "string",
                    "enum": ["auto_layout", "validate_canvas"],
                },
                "theme": {
                    "type": "string",
                    "enum": ["dark", "light", "toggle"],
                },
                "menu_action": {
                    "type": "string",
                    "enum": ["open", "close"],
                },
            },
        },
    ),
    LLMToolDefinition(
        name="list_circuits",
        description="List and search circuits owned by the current user, with optional sorting by updated_at, gate_count, or delay.",
        parameters={
            "type": "object",
            "properties": {
                "search": {"type": "string", "description": "Optional circuit name filter."},
                "sort_by": {
                    "type": "string",
                    "enum": ["updated_at", "gate_count", "logic_depth", "estimated_delay_ns", "name"],
                },
                "descending": {"type": "boolean"},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100},
            },
        },
    ),
    LLMToolDefinition(
        name="get_circuit_details",
        description="Inspect full circuit netlist JSON, inputs, outputs, gate count, logic depth, and delay for an owned circuit.",
        parameters={
            "type": "object",
            "properties": {
                "circuit_id": {"type": "string"},
                "circuit_name": {"type": "string"},
            },
        },
    ),
    LLMToolDefinition(
        name="validate_circuit_netlist",
        description="Validate a combinational digital circuit JSON netlist (inputs, outputs, gates of type AND/OR/NOT/NAND/NOR/XOR/XNOR) without saving.",
        parameters={
            "type": "object",
            "properties": {
                "circuit_json": {
                    "type": "object",
                    "properties": {
                        "inputs": {"type": "array", "items": {"type": "string"}},
                        "outputs": {"type": "array", "items": {"type": "string"}},
                        "gates": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "id": {"type": "string"},
                                    "type": {
                                        "type": "string",
                                        "enum": ["AND", "OR", "NOT", "NAND", "NOR", "XOR", "XNOR"],
                                    },
                                    "inputs": {"type": "array", "items": {"type": "string"}},
                                    "output": {"type": "string"},
                                },
                                "required": ["id", "type", "inputs"],
                            },
                        },
                    },
                    "required": ["inputs", "outputs", "gates"],
                }
            },
            "required": ["circuit_json"],
        },
    ),
    LLMToolDefinition(
        name="create_circuit",
        description="Create, validate, analyze timing, and save a new combinational digital logic circuit in PostgreSQL, optionally opening it in the Designer.",
        parameters={
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "description": {"type": "string"},
                "circuit_json": {
                    "type": "object",
                    "properties": {
                        "inputs": {"type": "array", "items": {"type": "string"}},
                        "outputs": {"type": "array", "items": {"type": "string"}},
                        "gates": {
                            "type": "array",
                            "items": {
                                "type": "object",
                                "properties": {
                                    "id": {"type": "string"},
                                    "type": {
                                        "type": "string",
                                        "enum": ["AND", "OR", "NOT", "NAND", "NOR", "XOR", "XNOR"],
                                    },
                                    "inputs": {"type": "array", "items": {"type": "string"}},
                                    "output": {"type": "string"},
                                },
                                "required": ["id", "type", "inputs"],
                            },
                        },
                    },
                    "required": ["inputs", "outputs", "gates"],
                },
                "open_in_designer": {"type": "boolean"},
            },
            "required": ["name", "circuit_json"],
        },
    ),
    LLMToolDefinition(
        name="update_circuit",
        description="Edit an existing owned circuit's name, description, or netlist JSON and re-run validation and timing analysis.",
        parameters={
            "type": "object",
            "properties": {
                "circuit_id": {"type": "string"},
                "circuit_name": {"type": "string"},
                "name": {"type": "string"},
                "description": {"type": "string"},
                "circuit_json": {"type": "object"},
                "refresh_canvas": {"type": "boolean"},
            },
        },
    ),
    LLMToolDefinition(
        name="delete_circuit",
        description="Delete an owned circuit and its associated verification history and reports. ALWAYS requires explicit user confirmation before executing.",
        parameters={
            "type": "object",
            "properties": {
                "circuit_id": {"type": "string"},
                "circuit_name": {"type": "string"},
            },
        },
    ),
    LLMToolDefinition(
        name="simulate_circuit",
        description="Run live Boolean simulation on a circuit with binary input vector(s) and highlight live signal values on the designer canvas.",
        parameters={
            "type": "object",
            "properties": {
                "circuit_id": {"type": "string"},
                "circuit_name": {"type": "string"},
                "inputs": {
                    "type": "object",
                    "description": "Single input vector mapping pin names to 0 or 1.",
                    "additionalProperties": {"type": "integer"},
                },
                "vectors": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "additionalProperties": {"type": "integer"},
                    },
                },
            },
        },
    ),
    LLMToolDefinition(
        name="generate_truth_table",
        description="Generate the exhaustive truth table for a circuit and optionally download it as CSV.",
        parameters={
            "type": "object",
            "properties": {
                "circuit_id": {"type": "string"},
                "circuit_name": {"type": "string"},
                "export_csv": {"type": "boolean"},
            },
        },
    ),
    LLMToolDefinition(
        name="verify_circuit_spec",
        description="Verify circuit behavior automatically against expected Boolean expressions or a golden reference circuit.",
        parameters={
            "type": "object",
            "properties": {
                "circuit_id": {"type": "string"},
                "circuit_name": {"type": "string"},
                "expected_expressions": {
                    "type": "object",
                    "additionalProperties": {"type": "string"},
                    "description": "Map of output name to expected Boolean expression, e.g. {'Sum': 'A ^ B ^ Cin'}.",
                },
                "reference_circuit_id": {"type": "string"},
                "reference_circuit_name": {"type": "string"},
            },
        },
    ),
    LLMToolDefinition(
        name="check_circuit_equivalence",
        description="Formally prove Boolean equivalence via SymPy SAT between a circuit and another saved circuit or target Boolean expressions.",
        parameters={
            "type": "object",
            "properties": {
                "circuit_id": {"type": "string"},
                "circuit_name": {"type": "string"},
                "target_circuit_id": {"type": "string"},
                "target_circuit_name": {"type": "string"},
                "target_expressions": {
                    "type": "object",
                    "additionalProperties": {"type": "string"},
                },
            },
        },
    ),
    LLMToolDefinition(
        name="generate_test_vectors",
        description="Generate ATPG, exhaustive, or random test vectors and optionally compact them using set cover.",
        parameters={
            "type": "object",
            "properties": {
                "circuit_id": {"type": "string"},
                "circuit_name": {"type": "string"},
                "strategy": {"type": "string", "enum": ["atpg", "exhaustive", "random"]},
                "fault_models": {
                    "type": "array",
                    "items": {"type": "string", "enum": ["SA0", "SA1", "GATE_MUTATION"]},
                },
                "reduce_vectors": {"type": "boolean"},
                "max_vectors": {"type": "integer", "minimum": 1, "maximum": 256},
            },
        },
    ),
    LLMToolDefinition(
        name="run_fault_simulation",
        description="Inject stuck-at-0, stuck-at-1, gate mutation, and bridging faults and compute fault coverage metrics.",
        parameters={
            "type": "object",
            "properties": {
                "circuit_id": {"type": "string"},
                "circuit_name": {"type": "string"},
                "fault_models": {
                    "type": "array",
                    "items": {
                        "type": "string",
                        "enum": ["SA0", "SA1", "GATE_MUTATION", "BRIDGING_AND", "BRIDGING_OR"],
                    },
                },
                "max_bridging_pairs": {"type": "integer", "minimum": 1, "maximum": 50},
            },
        },
    ),
    LLMToolDefinition(
        name="simplify_circuit_boolean",
        description="Optimize circuit Boolean expressions using SymPy (DNF/CNF) and synthesize a minimized gate netlist.",
        parameters={
            "type": "object",
            "properties": {
                "circuit_id": {"type": "string"},
                "circuit_name": {"type": "string"},
                "form": {"type": "string", "enum": ["dnf", "cnf", "both"]},
                "load_to_canvas": {"type": "boolean"},
            },
        },
    ),
    LLMToolDefinition(
        name="analyze_circuit_timing",
        description="Compute logic depth, gate distribution, fanout stats, and critical-path propagation delay in nanoseconds.",
        parameters={
            "type": "object",
            "properties": {
                "circuit_id": {"type": "string"},
                "circuit_name": {"type": "string"},
            },
        },
    ),
    LLMToolDefinition(
        name="generate_and_download_pdf_report",
        description="Generate a comprehensive ReportLab PDF verification report and trigger an immediate download in the browser.",
        parameters={
            "type": "object",
            "properties": {
                "circuit_id": {"type": "string"},
                "circuit_name": {"type": "string"},
                "title": {"type": "string"},
                "include_truth_table": {"type": "boolean"},
                "include_fault_analysis": {"type": "boolean"},
                "include_simplification": {"type": "boolean"},
                "include_timing_analysis": {"type": "boolean"},
                "trigger_browser_download": {"type": "boolean"},
            },
        },
    ),
    LLMToolDefinition(
        name="get_analytics_summary",
        description="Get engineering analytics across all circuits or detailed analytics for one specific circuit.",
        parameters={
            "type": "object",
            "properties": {
                "circuit_id": {"type": "string"},
                "circuit_name": {"type": "string"},
            },
        },
    ),
    LLMToolDefinition(
        name="list_verification_history",
        description="Query and filter verification/simulation/fault/simplification history runs and generated PDF reports.",
        parameters={
            "type": "object",
            "properties": {
                "circuit_id": {"type": "string"},
                "circuit_name": {"type": "string"},
                "run_type": {
                    "type": "string",
                    "enum": [
                        "simulation",
                        "truth_table",
                        "automated_verification",
                        "equivalence_check",
                        "fault_simulation",
                        "test_vector_generation",
                        "boolean_simplification",
                    ],
                },
                "passed_only": {"type": "boolean"},
                "failed_only": {"type": "boolean"},
                "sort_by": {"type": "string", "enum": ["created_at", "execution_time_ms"]},
                "limit": {"type": "integer", "minimum": 1, "maximum": 100},
            },
        },
    ),
    LLMToolDefinition(
        name="get_user_and_agent_settings",
        description="Retrieve the signed-in user's public profile info and AI voice agent preferences (never passwords or secrets).",
        parameters={"type": "object", "properties": {}},
    ),
    LLMToolDefinition(
        name="update_agent_settings",
        description="Update the user's AI Voice Agent preferences (name, voice accent, speaking speed, personality, language, wake-word, auto_respond, memory_enabled).",
        parameters={
            "type": "object",
            "properties": {
                "agent_name": {"type": "string"},
                "voice_accent": {"type": "string"},
                "speaking_speed": {"type": "number", "minimum": 0.5, "maximum": 2.0},
                "personality": {
                    "type": "string",
                    "enum": [
                        "professional_helpful",
                        "concise_technical",
                        "friendly_mentor",
                        "analytical_auditor",
                        "custom",
                    ],
                },
                "custom_personality_prompt": {"type": "string"},
                "language": {"type": "string"},
                "wake_word_enabled": {"type": "boolean"},
                "auto_respond": {"type": "boolean"},
                "memory_enabled": {"type": "boolean"},
            },
        },
    ),
    LLMToolDefinition(
        name="save_user_memory",
        description="Save a durable user preference or engineering convention in long-term agent memory.",
        parameters={
            "type": "object",
            "properties": {
                "memory_key": {"type": "string"},
                "memory_value": {"type": "string"},
                "category": {
                    "type": "string",
                    "enum": ["preference", "workflow", "project_note"],
                },
            },
            "required": ["memory_key", "memory_value"],
        },
    ),
    LLMToolDefinition(
        name="clear_agent_data",
        description="Clear stored agent memories or conversation messages. ALWAYS requires explicit user confirmation.",
        parameters={
            "type": "object",
            "properties": {
                "target": {"type": "string", "enum": ["memories", "conversation_history"]},
                "conversation_id": {"type": "string"},
            },
            "required": ["target"],
        },
    ),
    LLMToolDefinition(
        name="explain_website_feature",
        description="Return structured accurate guidance explaining how to use any feature of The Logic Detective & EEE Virtual Lab platform.",
        parameters={
            "type": "object",
            "properties": {
                "topic": {
                    "type": "string",
                    "description": "Topic such as designer, gates, truth_table, fault_simulation, atpg, optimization, equivalence, timing, pdf_reports, voice_agent, eee_lab, eee_learning, oscilloscope.",
                }
            },
            "required": ["topic"],
        },
    ),
    LLMToolDefinition(
        name="list_eee_components",
        description="Browse the categorized Electrical & Electronics Engineering (EEE) Virtual Lab component catalog (Basic, Sources, Semiconductors, Analog, Digital/Sequential, Machines, Power Electronics, Instruments).",
        parameters={
            "type": "object",
            "properties": {
                "category": {"type": "string", "description": "Optional category A through H."},
                "search": {"type": "string"},
            },
        },
    ),
    LLMToolDefinition(
        name="list_eee_circuits",
        description="List user's saved Electrical & Electronics Engineering Lab schematics.",
        parameters={
            "type": "object",
            "properties": {"search": {"type": "string"}, "limit": {"type": "integer"}},
        },
    ),
    LLMToolDefinition(
        name="build_custom_eee_circuit",
        description="Build and simulate a custom Electrical & Electronics Engineering schematic from any list of catalog components (e.g., resistor, potentiometer, capacitor, inductor, diode, led, switch, dc_voltage, ac_voltage, opamp, ground) and optional wires.",
        parameters={
            "type": "object",
            "properties": {
                "name": {"type": "string"},
                "description": {"type": "string"},
                "domain_mode": {
                    "type": "string",
                    "enum": ["mixed", "analog", "power", "machine", "digital"],
                },
                "components": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "id": {"type": "string"},
                            "type": {"type": "string", "description": "Catalog component type such as resistor, potentiometer, capacitor, inductor, dc_voltage, ac_voltage, diode, led, switch_spst, ground, digital_multimeter, oscilloscope."},
                            "label": {"type": "string"},
                            "params": {"type": "object"},
                        },
                        "required": ["type"],
                    },
                },
                "wires": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "source_component": {"type": "string"},
                            "source_pin": {"type": "string"},
                            "target_component": {"type": "string"},
                            "target_pin": {"type": "string"},
                            "net_name": {"type": "string"},
                        },
                        "required": ["source_component", "source_pin", "target_component", "target_pin"],
                    },
                },
                "open_in_lab": {"type": "boolean"},
            },
            "required": ["components"],
        },
    ),
    LLMToolDefinition(
        name="update_eee_circuit",
        description="Modify the active or saved EEE Virtual Lab circuit (update component parameter values like resistance/voltage/wiper_pct, add a missing component like ground, or remove a component), re-simulate, and update the live canvas.",
        parameters={
            "type": "object",
            "properties": {
                "eee_circuit_id": {"type": "string"},
                "eee_circuit_name": {"type": "string"},
                "component_updates": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "component_id": {"type": "string"},
                            "component_type": {"type": "string"},
                            "label": {"type": "string"},
                            "params": {"type": "object"},
                        },
                    },
                },
                "add_ground": {"type": "boolean", "description": "If true, add and connect a missing ground terminal automatically."},
                "remove_component_id": {"type": "string"},
            },
        },
    ),
    LLMToolDefinition(
        name="design_eee_template_circuit",
        description="Automatically synthesize, wire, validate, save, open in EEE Lab, and run REAL simulation for standard engineering topologies using exact physics equations.",
        parameters={
            "type": "object",
            "properties": {
                "template": {
                    "type": "string",
                    "enum": [
                        "rc_low_pass",
                        "rc_high_pass",
                        "voltage_divider",
                        "rlc_series",
                        "bridge_rectifier",
                        "half_wave_rectifier",
                        "zener_regulator",
                        "inverting_amp",
                        "non_inverting_amp",
                        "buck_converter",
                        "boost_converter",
                        "buck_boost_converter",
                        "inverter_spwm",
                        "controlled_rectifier",
                        "dc_motor",
                        "induction_motor",
                        "counter_4bit",
                    ],
                    "description": "Engineering topology to synthesize.",
                },
                "name": {"type": "string"},
                "cutoff_hz": {"type": "number", "description": "Target cutoff frequency in Hz for filters (calculates exact R/C)."},
                "vin_v": {"type": "number", "description": "DC input voltage."},
                "vac_rms_v": {"type": "number", "description": "AC RMS input voltage (e.g. 12V AC)."},
                "r1_ohm": {"type": "number"},
                "r2_ohm": {"type": "number"},
                "c_f": {"type": "number"},
                "l_h": {"type": "number"},
                "gain": {"type": "number", "description": "Closed-loop amplifier gain magnitude."},
                "duty_cycle_pct": {"type": "number", "description": "PWM duty cycle percentage (10..90)."},
                "v_zener_v": {"type": "number"},
                "open_in_lab": {"type": "boolean"},
            },
            "required": ["template"],
        },
    ),
    LLMToolDefinition(
        name="simulate_eee_circuit",
        description="Run the real Modified Nodal Analysis / AC / Transient / Power Electronics / Machine / Digital simulator on an active or saved EEE schematic and return exact voltages, currents, powers, cutoff/resonance, and waveforms.",
        parameters={
            "type": "object",
            "properties": {
                "eee_circuit_id": {"type": "string"},
                "eee_circuit_name": {"type": "string"},
                "mode": {
                    "type": "string",
                    "enum": ["all", "dc_op", "dc_sweep", "ac_sweep", "transient", "power_electronics", "machine", "digital_sequential"],
                },
                "t_stop_s": {"type": "number"},
                "load_torque_nm": {"type": "number"},
            },
        },
    ),
    LLMToolDefinition(
        name="validate_eee_circuit",
        description="Inspect an EEE circuit for missing ground, open circuits, floating nodes, short circuits, reversed polarity, overload risks, and explain why a circuit is not working.",
        parameters={
            "type": "object",
            "properties": {
                "eee_circuit_id": {"type": "string"},
                "eee_circuit_name": {"type": "string"},
            },
        },
    ),
    LLMToolDefinition(
        name="load_eee_experiment",
        description="Browse or open a guided engineering student experiment in the EEE Learning Portal or directly into the EEE Virtual Lab.",
        parameters={
            "type": "object",
            "properties": {
                "subject": {"type": "string"},
                "experiment_id": {"type": "string"},
                "open_in_lab": {"type": "boolean"},
            },
        },
    ),
]


def _page_to_path(page: str, circuit_id: Optional[str] = None) -> str:
    mapping = {
        "landing": "/",
        "dashboard": "/dashboard",
        "designer": f"/designer/{circuit_id}" if circuit_id else "/designer",
        "analytics": "/analytics",
        "history": "/history",
        "profile": "/profile",
        "agent_settings": "/agent-settings",
        "eee_lab": f"/eee-lab/{circuit_id}" if circuit_id else "/eee-lab",
        "eee_learning": "/eee-learning",
    }
    return mapping.get(page, "/dashboard")


def request_confirmation_for_tool(
    db: Session,
    *,
    current_user: User,
    task_id: str,
    conversation_id: str,
    user_command: str,
    tool_name: str,
    args: Dict[str, Any],
    fallback_circuit_id: Optional[str] = None,
) -> Tuple[AgentExecutionLog, Dict[str, Any]]:
    """Validate destructive request target and create a pending confirmation gate."""
    if tool_name == "delete_circuit":
        circuit = _resolve_owned_circuit(
            db,
            current_user.id,
            circuit_id=args.get("circuit_id"),
            circuit_name=args.get("circuit_name"),
            fallback_circuit_id=fallback_circuit_id,
        )
        sanitized_args = {"circuit_id": circuit.id, "circuit_name": circuit.name}
        action_desc = f"Permanently delete circuit '{circuit.name}' ({circuit.gate_count} gates) and all its verification runs, fault simulations, and reports."
        target_summary = f"Circuit: {circuit.name} ({circuit.id})"
    elif tool_name == "clear_agent_data":
        target = str(args.get("target") or "memories")
        conv_id = args.get("conversation_id") or conversation_id
        sanitized_args = {"target": target, "conversation_id": conv_id}
        if target == "memories":
            action_desc = "Permanently delete all saved AI agent memories for your account."
            target_summary = "All Saved Agent Memories"
        else:
            action_desc = "Permanently delete the active AI conversation history."
            target_summary = f"Conversation {conv_id}"
    else:
        raise LogicDetectiveError(f"Tool '{tool_name}' is not a registered destructive action.")

    token = f"confirm_{uuid.uuid4().hex}"
    log = AgentExecutionLog(
        user_id=current_user.id,
        conversation_id=conversation_id,
        task_id=task_id,
        user_command=user_command,
        planned_steps_json=[],
        tool_name=tool_name,
        tool_args_json=sanitized_args,
        status="pending_confirmation",
        requires_confirmation=True,
        confirmation_token=token,
        result_summary=action_desc,
    )
    db.add(log)
    db.commit()
    db.refresh(log)

    pending_info = {
        "confirmation_token": token,
        "tool_name": tool_name,
        "action_description": action_desc,
        "target_summary": target_summary,
    }
    return log, pending_info


def execute_confirmed_destructive_tool(
    db: Session,
    *,
    current_user: User,
    log: AgentExecutionLog,
) -> Tuple[str, List[Dict[str, Any]]]:
    """Execute an approved destructive action stored in AgentExecutionLog."""
    ui_actions: List[Dict[str, Any]] = []
    if log.tool_name == "delete_circuit":
        cid = str(log.tool_args_json.get("circuit_id") or "")
        circuit = circuit_service.get_owned_circuit(db, cid, current_user.id)
        name = circuit.name
        circuit_service.delete_circuit(db, circuit)
        ui_actions.append({"type": "refresh_data", "payload": {"scope": "circuits"}})
        return f"Deleted circuit '{name}' and its associated history.", ui_actions

    if log.tool_name == "clear_agent_data":
        target = str(log.tool_args_json.get("target") or "memories")
        if target == "memories":
            deleted = (
                db.query(AgentMemory)
                .filter(AgentMemory.user_id == current_user.id)
                .delete()
            )
            db.commit()
            ui_actions.append({"type": "refresh_agent_settings", "payload": {}})
            return f"Cleared {deleted} saved agent memory item(s).", ui_actions
        conv_id = str(log.tool_args_json.get("conversation_id") or "")
        conv = (
            db.query(AgentConversation)
            .filter(
                AgentConversation.id == conv_id,
                AgentConversation.user_id == current_user.id,
            )
            .first()
        )
        if conv is not None:
            db.delete(conv)
            db.commit()
        ui_actions.append({"type": "conversation_cleared", "payload": {"conversation_id": conv_id}})
        return "Cleared conversation history.", ui_actions

    raise LogicDetectiveError(f"Unsupported confirmed tool '{log.tool_name}'.")


def execute_tool(
    *,
    db: Session,
    current_user: User,
    tool_name: str,
    args: Dict[str, Any],
    ui_context: Optional[AgentUIContext],
    ui_actions_out: List[Dict[str, Any]],
) -> Dict[str, Any]:
    """Execute an authorized website automation tool against real services and DB."""
    fallback_cid = ui_context.active_circuit_id if ui_context else None

    if tool_name == "navigate_page":
        page = str(args.get("page") or "dashboard")
        cid = args.get("circuit_id")
        cname = args.get("circuit_name")
        if page == "designer" and (cid or cname):
            circuit = _resolve_owned_circuit(
                db, current_user.id, circuit_id=cid, circuit_name=cname
            )
            path = _page_to_path("designer", circuit.id)
            ui_actions_out.append({"type": "navigate", "payload": {"path": path}})
            return {"navigated_to": path, "circuit_id": circuit.id, "circuit_name": circuit.name}
        if page == "eee_lab" and (cid or cname):
            ec = _resolve_owned_eee_circuit(
                db, current_user.id, circuit_id=cid, circuit_name=cname
            )
            path = _page_to_path("eee_lab", ec.id)
            ui_actions_out.append({"type": "navigate", "payload": {"path": path}})
            return {"navigated_to": path, "eee_circuit_id": ec.id, "name": ec.name}
        path = _page_to_path(page, cid)
        ui_actions_out.append({"type": "navigate", "payload": {"path": path}})
        return {"navigated_to": path}

    if tool_name == "control_ui":
        applied: List[str] = []
        if args.get("workbench_tab"):
            ui_actions_out.append(
                {"type": "switch_workbench_tab", "payload": {"tab": args["workbench_tab"]}}
            )
            applied.append(f"tab:{args['workbench_tab']}")
        if args.get("eee_tab"):
            ui_actions_out.append(
                {"type": "switch_eee_tab", "payload": {"tab": args["eee_tab"]}}
            )
            applied.append(f"eee_tab:{args['eee_tab']}")
        if args.get("history_status") is not None or args.get("history_run_type") is not None:
            ui_actions_out.append(
                {
                    "type": "filter_history",
                    "payload": {
                        "status": args.get("history_status") or "all",
                        "run_type": args.get("history_run_type") or "",
                    },
                }
            )
            applied.append("history_filter")
        if args.get("dashboard_search") is not None:
            ui_actions_out.append({"type": "navigate", "payload": {"path": "/dashboard"}})
            ui_actions_out.append(
                {"type": "search_dashboard", "payload": {"query": str(args.get("dashboard_search") or "")}}
            )
            applied.append(f"search:{args.get('dashboard_search')}")
        if args.get("flow_mode"):
            ui_actions_out.append(
                {"type": "set_eee_flow_mode", "payload": {"mode": args["flow_mode"]}}
            )
            applied.append(f"flow:{args['flow_mode']}")
        if args.get("modal_action"):
            ui_actions_out.append(
                {"type": "modal_action", "payload": {"action": args["modal_action"]}}
            )
            applied.append(f"modal:{args['modal_action']}")
        if args.get("canvas_action"):
            ui_actions_out.append(
                {"type": "canvas_action", "payload": {"action": args["canvas_action"]}}
            )
            applied.append(f"canvas:{args['canvas_action']}")
        if args.get("theme"):
            ui_actions_out.append(
                {"type": "set_theme", "payload": {"theme": args["theme"]}}
            )
            applied.append(f"theme:{args['theme']}")
        if args.get("menu_action"):
            ui_actions_out.append(
                {"type": "menu_action", "payload": {"action": args["menu_action"]}}
            )
            applied.append(f"menu:{args['menu_action']}")
        return {"status": "applied", "actions": applied}

    if tool_name == "list_circuits":
        search = args.get("search")
        limit = int(args.get("limit") or 50)
        total, items = circuit_service.list_circuits(
            db, owner_id=current_user.id, limit=min(100, max(1, limit)), search=search
        )
        sort_by = str(args.get("sort_by") or "updated_at")
        desc = bool(args.get("descending", True))
        if sort_by in ("gate_count", "logic_depth", "estimated_delay_ns", "name", "updated_at"):
            items = sorted(items, key=lambda c: getattr(c, sort_by), reverse=desc)
        return {
            "total": total,
            "circuits": [
                {
                    "id": c.id,
                    "name": c.name,
                    "description": c.description,
                    "inputs": c.input_names,
                    "outputs": c.output_names,
                    "gate_count": c.gate_count,
                    "logic_depth": c.logic_depth,
                    "estimated_delay_ns": c.estimated_delay_ns,
                    "is_valid": c.is_valid,
                }
                for c in items
            ],
        }

    if tool_name == "get_circuit_details":
        circuit = _resolve_owned_circuit(
            db,
            current_user.id,
            circuit_id=args.get("circuit_id"),
            circuit_name=args.get("circuit_name"),
            fallback_circuit_id=fallback_cid,
        )
        return {
            "id": circuit.id,
            "name": circuit.name,
            "description": circuit.description,
            "inputs": circuit.input_names,
            "outputs": circuit.output_names,
            "gate_count": circuit.gate_count,
            "logic_depth": circuit.logic_depth,
            "estimated_delay_ns": circuit.estimated_delay_ns,
            "is_valid": circuit.is_valid,
            "circuit_json": circuit.circuit_json,
        }

    if tool_name == "validate_circuit_netlist":
        raw_def = _extract_digital_circuit_json(args)
        cdef = CircuitDefinition.model_validate(raw_def)
        val, _ = validate_circuit(cdef)
        return val.model_dump()

    if tool_name == "create_circuit":
        raw_def = _extract_digital_circuit_json(args)
        cdef = CircuitDefinition.model_validate(raw_def)
        circuit_name = str(args.get("name") or "AI Logic Circuit").strip()[:160]
        created = circuit_service.create_circuit(
            db,
            current_user.id,
            CircuitCreate(
                name=circuit_name,
                description=str(args.get("description") or ""),
                circuit_json=cdef,
            ),
        )
        ui_actions_out.append({"type": "refresh_data", "payload": {"scope": "circuits"}})
        if args.get("open_in_designer", True):
            ui_actions_out.append(
                {"type": "navigate", "payload": {"path": f"/designer/{created.id}"}}
            )
        return {
            "id": created.id,
            "name": created.name,
            "gate_count": created.gate_count,
            "logic_depth": created.logic_depth,
            "estimated_delay_ns": created.estimated_delay_ns,
            "inputs": created.input_names,
            "outputs": created.output_names,
        }

    if tool_name == "update_circuit":
        circuit = _resolve_owned_circuit(
            db,
            current_user.id,
            circuit_id=args.get("circuit_id"),
            circuit_name=args.get("circuit_name"),
            fallback_circuit_id=fallback_cid,
        )
        cdef = (
            CircuitDefinition.model_validate(args["circuit_json"])
            if args.get("circuit_json") is not None
            else None
        )
        updated = circuit_service.update_circuit(
            db,
            circuit,
            CircuitUpdate(
                name=args.get("name"),
                description=args.get("description"),
                circuit_json=cdef,
            ),
        )
        ui_actions_out.append({"type": "refresh_data", "payload": {"scope": "circuits"}})
        if args.get("refresh_canvas", True) and args.get("circuit_json") is not None:
            ui_actions_out.append(
                {
                    "type": "load_netlist_to_canvas",
                    "payload": {"circuit_id": updated.id, "circuit_json": updated.circuit_json},
                }
            )
        return {
            "id": updated.id,
            "name": updated.name,
            "gate_count": updated.gate_count,
            "logic_depth": updated.logic_depth,
            "estimated_delay_ns": updated.estimated_delay_ns,
        }

    if tool_name == "simulate_circuit":
        circuit = _resolve_owned_circuit(
            db,
            current_user.id,
            circuit_id=args.get("circuit_id"),
            circuit_name=args.get("circuit_name"),
            fallback_circuit_id=fallback_cid,
        )
        compiled = compile_circuit_or_raise(circuit.circuit_json)
        vectors = args.get("vectors")
        if not vectors:
            single = args.get("inputs")
            if not single:
                single = {inp: 0 for inp in compiled.inputs}
            vectors = [single]

        t0 = time.perf_counter()
        results = simulate_vectors(compiled, vectors)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)

        run = VerificationRun(
            circuit_id=circuit.id,
            user_id=current_user.id,
            run_type="simulation",
            status="completed",
            passed=None,
            summary=f"AI simulated {len(vectors)} input vector(s).",
            input_payload={"vector_count": len(vectors)},
            result_payload={"results": [r.model_dump() for r in results[:20]]},
            execution_time_ms=elapsed_ms,
        )
        db.add(run)
        db.commit()

        if results:
            ui_actions_out.append(
                {
                    "type": "set_live_signals",
                    "payload": {
                        "circuit_id": circuit.id,
                        "node_values": results[0].node_values,
                    },
                }
            )
            ui_actions_out.append(
                {"type": "switch_workbench_tab", "payload": {"tab": "simulate"}}
            )
        return {
            "circuit_id": circuit.id,
            "circuit_name": circuit.name,
            "results": [r.model_dump() for r in results[:16]],
            "execution_time_ms": elapsed_ms,
        }

    if tool_name == "generate_truth_table":
        circuit = _resolve_owned_circuit(
            db,
            current_user.id,
            circuit_id=args.get("circuit_id"),
            circuit_name=args.get("circuit_name"),
            fallback_circuit_id=fallback_cid,
        )
        compiled = compile_circuit_or_raise(circuit.circuit_json)
        t0 = time.perf_counter()
        rows = generate_truth_table(compiled)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)

        run = VerificationRun(
            circuit_id=circuit.id,
            user_id=current_user.id,
            run_type="truth_table",
            status="completed",
            passed=None,
            summary=f"AI generated {len(rows)}-row truth table.",
            input_payload={},
            result_payload={"total_rows": len(rows)},
            execution_time_ms=elapsed_ms,
        )
        db.add(run)
        db.commit()

        active_route = ui_context.current_route if ui_context else ""
        if fallback_cid != circuit.id or not active_route.startswith("/designer"):
            ui_actions_out.append(
                {"type": "navigate", "payload": {"path": f"/designer/{circuit.id}"}}
            )
        ui_actions_out.append(
            {"type": "switch_workbench_tab", "payload": {"tab": "truth_table"}}
        )
        if args.get("export_csv"):
            headers_line = ",".join(compiled.inputs + compiled.outputs)
            csv_lines = [headers_line]
            for r in rows:
                csv_lines.append(
                    ",".join(
                        [str(r.inputs[i]) for i in compiled.inputs]
                        + [str(r.outputs[o]) for o in compiled.outputs]
                    )
                )
            ui_actions_out.append(
                {
                    "type": "download_csv",
                    "payload": {
                        "file_name": f"truth_table_{circuit.id}.csv",
                        "content": "\n".join(csv_lines),
                    },
                }
            )

        return {
            "circuit_id": circuit.id,
            "circuit_name": circuit.name,
            "input_names": compiled.inputs,
            "output_names": compiled.outputs,
            "total_rows": len(rows),
            "sample_rows": [r.model_dump() for r in rows[:32]],
            "execution_time_ms": elapsed_ms,
        }

    if tool_name == "verify_circuit_spec":
        circuit = _resolve_owned_circuit(
            db,
            current_user.id,
            circuit_id=args.get("circuit_id"),
            circuit_name=args.get("circuit_name"),
            fallback_circuit_id=fallback_cid,
        )
        compiled = compile_circuit_or_raise(circuit.circuit_json)

        ref_json = None
        if args.get("reference_circuit_id") or args.get("reference_circuit_name"):
            ref_circuit = _resolve_owned_circuit(
                db,
                current_user.id,
                circuit_id=args.get("reference_circuit_id"),
                circuit_name=args.get("reference_circuit_name"),
            )
            ref_json = ref_circuit.circuit_json

        t0 = time.perf_counter()
        res = verify_against_specification(
            compiled,
            expected_expressions=args.get("expected_expressions"),
            reference_circuit_json=ref_json,
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)

        run = VerificationRun(
            circuit_id=circuit.id,
            user_id=current_user.id,
            run_type="automated_verification",
            status="completed",
            passed=res["passed"],
            summary=res["summary"],
            input_payload={"mode": res["mode"]},
            result_payload={
                "passed": res["passed"],
                "accuracy_pct": res["accuracy_pct"],
                "failed_cases": res["failed_cases"],
                "total_cases_checked": res["total_cases_checked"],
            },
            execution_time_ms=elapsed_ms,
        )
        db.add(run)
        db.commit()

        ui_actions_out.append({"type": "switch_workbench_tab", "payload": {"tab": "verify"}})
        return {
            "circuit_id": circuit.id,
            "circuit_name": circuit.name,
            "passed": res["passed"],
            "accuracy_pct": res["accuracy_pct"],
            "passed_cases": res["passed_cases"],
            "failed_cases": res["failed_cases"],
            "total_cases_checked": res["total_cases_checked"],
            "mismatches": [m.model_dump() for m in res["mismatches"][:10]],
            "summary": res["summary"],
        }

    if tool_name == "check_circuit_equivalence":
        circuit = _resolve_owned_circuit(
            db,
            current_user.id,
            circuit_id=args.get("circuit_id"),
            circuit_name=args.get("circuit_name"),
            fallback_circuit_id=fallback_cid,
        )
        compiled_a = compile_circuit_or_raise(circuit.circuit_json)
        compiled_b = None
        if args.get("target_circuit_id") or args.get("target_circuit_name"):
            target = _resolve_owned_circuit(
                db,
                current_user.id,
                circuit_id=args.get("target_circuit_id"),
                circuit_name=args.get("target_circuit_name"),
            )
            compiled_b = compile_circuit_or_raise(target.circuit_json)

        t0 = time.perf_counter()
        res = check_equivalence(
            compiled_a,
            compiled_b=compiled_b,
            target_expressions=args.get("target_expressions"),
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)

        run = VerificationRun(
            circuit_id=circuit.id,
            user_id=current_user.id,
            run_type="equivalence_check",
            status="completed",
            passed=res["equivalent"],
            summary=res["summary"],
            input_payload={"target_circuit_id": args.get("target_circuit_id")},
            result_payload={
                "equivalent": res["equivalent"],
                "checked_outputs": [d.model_dump() for d in res["checked_outputs"]],
            },
            execution_time_ms=elapsed_ms,
        )
        db.add(run)
        db.commit()

        ui_actions_out.append(
            {"type": "switch_workbench_tab", "payload": {"tab": "optimize"}}
        )
        return {
            "circuit_id": circuit.id,
            "circuit_name": circuit.name,
            "equivalent": res["equivalent"],
            "checked_outputs": [d.model_dump() for d in res["checked_outputs"]],
            "summary": res["summary"],
        }

    if tool_name == "generate_test_vectors":
        circuit = _resolve_owned_circuit(
            db,
            current_user.id,
            circuit_id=args.get("circuit_id"),
            circuit_name=args.get("circuit_name"),
            fallback_circuit_id=fallback_cid,
        )
        compiled = compile_circuit_or_raise(circuit.circuit_json)
        strategy = TestGenStrategy(str(args.get("strategy") or "atpg"))
        raw_models = args.get("fault_models") or ["SA0", "SA1"]
        models = [FaultModelType(m) for m in raw_models]

        t0 = time.perf_counter()
        res = generate_test_vectors(
            compiled,
            strategy=strategy,
            fault_models=models,
            max_vectors=int(args.get("max_vectors") or 64),
            reduce_vectors=bool(args.get("reduce_vectors", True)),
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)

        run = VerificationRun(
            circuit_id=circuit.id,
            user_id=current_user.id,
            run_type="test_vector_generation",
            status="completed",
            passed=True,
            summary=(
                f"AI generated {res['reduced_count']} {res['strategy']} vector(s) "
                f"({res['fault_coverage_pct']}% fault coverage)."
            ),
            input_payload={"strategy": strategy.value},
            result_payload={
                "original_count": res["original_count"],
                "reduced_count": res["reduced_count"],
                "fault_coverage_pct": res["fault_coverage_pct"],
            },
            execution_time_ms=elapsed_ms,
        )
        db.add(run)
        db.commit()

        ui_actions_out.append({"type": "switch_workbench_tab", "payload": {"tab": "faults"}})
        return {
            "circuit_id": circuit.id,
            "circuit_name": circuit.name,
            "strategy": res["strategy"],
            "original_count": res["original_count"],
            "reduced_count": res["reduced_count"],
            "reduction_pct": res["reduction_pct"],
            "fault_coverage_pct": res["fault_coverage_pct"],
            "vectors": res["vectors"][:30],
        }

    if tool_name == "run_fault_simulation":
        from app.models.fault_simulation import FaultSimulation

        circuit = _resolve_owned_circuit(
            db,
            current_user.id,
            circuit_id=args.get("circuit_id"),
            circuit_name=args.get("circuit_name"),
            fallback_circuit_id=fallback_cid,
        )
        compiled = compile_circuit_or_raise(circuit.circuit_json)
        raw_models = args.get("fault_models") or ["SA0", "SA1", "GATE_MUTATION"]
        fault_models = [FaultModelType(m) for m in raw_models]

        t0 = time.perf_counter()
        atpg = generate_test_vectors(
            compiled,
            strategy=TestGenStrategy.ATPG,
            fault_models=[
                m
                for m in fault_models
                if m in (FaultModelType.SA0, FaultModelType.SA1, FaultModelType.GATE_MUTATION)
            ]
            or [FaultModelType.SA0, FaultModelType.SA1],
            reduce_vectors=True,
        )
        vectors = atpg["vectors"]
        res = run_fault_simulation(
            compiled,
            vectors=vectors,
            fault_models=fault_models,
            max_bridging_pairs=int(args.get("max_bridging_pairs") or 15),
        )
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)

        fs_record = FaultSimulation(
            circuit_id=circuit.id,
            user_id=current_user.id,
            total_faults=res["total_faults"],
            detected_faults=res["detected_faults"],
            undetected_faults=res["undetected_faults"],
            fault_coverage_pct=res["fault_coverage_pct"],
            test_vectors_used=vectors,
            fault_details={
                "breakdown_by_type": [b.model_dump() for b in res["breakdown_by_type"]],
                "faults": [f.model_dump() for f in res["faults"]],
            },
        )
        db.add(fs_record)

        run = VerificationRun(
            circuit_id=circuit.id,
            user_id=current_user.id,
            run_type="fault_simulation",
            status="completed",
            passed=res["fault_coverage_pct"] >= 80.0,
            summary=(
                f"AI fault coverage: {res['fault_coverage_pct']}% "
                f"({res['detected_faults']}/{res['total_faults']} detected)."
            ),
            input_payload={"vector_count": len(vectors)},
            result_payload={
                "fault_coverage_pct": res["fault_coverage_pct"],
                "detected_faults": res["detected_faults"],
                "total_faults": res["total_faults"],
            },
            execution_time_ms=elapsed_ms,
        )
        db.add(run)
        db.commit()

        ui_actions_out.append({"type": "switch_workbench_tab", "payload": {"tab": "faults"}})
        return {
            "circuit_id": circuit.id,
            "circuit_name": circuit.name,
            "total_faults": res["total_faults"],
            "detected_faults": res["detected_faults"],
            "undetected_faults": res["undetected_faults"],
            "fault_coverage_pct": res["fault_coverage_pct"],
            "breakdown_by_type": [b.model_dump() for b in res["breakdown_by_type"]],
            "execution_time_ms": elapsed_ms,
        }

    if tool_name == "simplify_circuit_boolean":
        circuit = _resolve_owned_circuit(
            db,
            current_user.id,
            circuit_id=args.get("circuit_id"),
            circuit_name=args.get("circuit_name"),
            fallback_circuit_id=fallback_cid,
        )
        compiled = compile_circuit_or_raise(circuit.circuit_json)
        form = str(args.get("form") or "dnf")
        if form not in ("dnf", "cnf", "both"):
            form = "dnf"

        t0 = time.perf_counter()
        res = simplify_circuit(compiled, form=form, synthesize_netlist=True)
        elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 3)

        run = VerificationRun(
            circuit_id=circuit.id,
            user_id=current_user.id,
            run_type="boolean_simplification",
            status="completed",
            passed=True,
            summary=(
                f"AI simplified {len(res['outputs'])} output(s) with "
                f"{res['overall_reduction_pct']}% literal reduction."
            ),
            input_payload={"form": form},
            result_payload={
                "total_original_literals": res["total_original_literals"],
                "total_simplified_literals": res["total_simplified_literals"],
                "overall_reduction_pct": res["overall_reduction_pct"],
            },
            execution_time_ms=elapsed_ms,
        )
        db.add(run)
        db.commit()

        ui_actions_out.append(
            {"type": "switch_workbench_tab", "payload": {"tab": "optimize"}}
        )
        if args.get("load_to_canvas") and res.get("simplified_circuit_json"):
            ui_actions_out.append(
                {
                    "type": "load_netlist_to_canvas",
                    "payload": {
                        "circuit_id": circuit.id,
                        "circuit_json": res["simplified_circuit_json"],
                    },
                }
            )
        return {
            "circuit_id": circuit.id,
            "circuit_name": circuit.name,
            "total_original_literals": res["total_original_literals"],
            "total_simplified_literals": res["total_simplified_literals"],
            "overall_reduction_pct": res["overall_reduction_pct"],
            "simplified_gate_count": res["simplified_gate_count"],
            "outputs": [o.model_dump() for o in res["outputs"]],
        }

    if tool_name == "analyze_circuit_timing":
        circuit = _resolve_owned_circuit(
            db,
            current_user.id,
            circuit_id=args.get("circuit_id"),
            circuit_name=args.get("circuit_name"),
            fallback_circuit_id=fallback_cid,
        )
        compiled = compile_circuit_or_raise(circuit.circuit_json)
        timing = analyze_timing(compiled)
        ui_actions_out.append({"type": "switch_workbench_tab", "payload": {"tab": "timing"}})
        return {
            "circuit_id": circuit.id,
            "circuit_name": circuit.name,
            "gate_count": timing["gate_count"],
            "logic_depth": timing["logic_depth"],
            "estimated_critical_path_delay_ns": timing["estimated_critical_path_delay_ns"],
            "max_fanout": timing["max_fanout"],
            "average_fanout": timing["average_fanout"],
            "critical_path_nodes": [n.node_id for n in timing["critical_path"]],
            "gate_type_distribution": timing["gate_type_distribution"],
        }

    if tool_name == "generate_and_download_pdf_report":
        circuit = _resolve_owned_circuit(
            db,
            current_user.id,
            circuit_id=args.get("circuit_id"),
            circuit_name=args.get("circuit_name"),
            fallback_circuit_id=fallback_cid,
        )
        title = str(args.get("title") or f"{circuit.name} — Verification Audit Report")
        req = PDFReportRequest(
            title=title,
            include_truth_table=bool(args.get("include_truth_table", True)),
            include_fault_analysis=bool(args.get("include_fault_analysis", True)),
            include_simplification=bool(args.get("include_simplification", True)),
            include_timing_analysis=bool(args.get("include_timing_analysis", True)),
            max_truth_table_rows=64,
        )
        _, record = report_service.generate_circuit_pdf_report(
            db=db, circuit=circuit, user_id=current_user.id, request=req
        )
        if args.get("trigger_browser_download", True):
            ui_actions_out.append(
                {
                    "type": "download_pdf",
                    "payload": {
                        "circuit_id": circuit.id,
                        "title": title,
                        "file_name": record.file_name,
                        "request_body": req.model_dump(),
                    },
                }
            )
        ui_actions_out.append({"type": "refresh_data", "payload": {"scope": "history"}})
        return {
            "report_id": record.id,
            "circuit_id": circuit.id,
            "circuit_name": circuit.name,
            "title": record.title,
            "file_name": record.file_name,
            "byte_size": record.byte_size,
        }

    if tool_name == "get_analytics_summary":
        cid = args.get("circuit_id")
        cname = args.get("circuit_name")
        if cid or cname:
            try:
                circuit = _resolve_owned_circuit(
                    db,
                    current_user.id,
                    circuit_id=cid,
                    circuit_name=cname,
                )
                return {
                    "domain": "digital_logic",
                    **analytics_service.get_circuit_analytics(
                        db, circuit.id, current_user.id
                    ).model_dump(),
                }
            except (ResourceNotFoundError, LogicDetectiveError):
                ec = _resolve_owned_eee_circuit(
                    db,
                    current_user.id,
                    circuit_id=cid,
                    circuit_name=cname,
                    fallback_circuit_id=fallback_cid,
                )
                cdef = EEECircuitDefinition.model_validate(ec.circuit_json)
                sim_res = run_eee_simulation(cdef)
                return {
                    "domain": "eee_virtual_lab",
                    "eee_circuit_id": ec.id,
                    "name": ec.name,
                    "folder": ec.folder_name,
                    "domain_mode": ec.domain_mode,
                    "component_count": ec.component_count,
                    "wire_count": ec.wire_count,
                    "simulation_summary": _summarize_eee_sim_for_llm(sim_res),
                }

        overview = analytics_service.get_analytics_overview(db, current_user.id).model_dump()
        eee_rows = (
            db.query(EEECircuit)
            .filter(EEECircuit.owner_id == current_user.id)
            .order_by(EEECircuit.updated_at.desc())
            .all()
        )
        overview["eee_lab_summary"] = {
            "total_eee_circuits": len(eee_rows),
            "recent_eee_circuits": [
                {
                    "id": e.id,
                    "name": e.name,
                    "domain_mode": e.domain_mode,
                    "component_count": e.component_count,
                    "wire_count": e.wire_count,
                }
                for e in eee_rows[:10]
            ],
        }
        return overview

    if tool_name == "list_verification_history":
        query = db.query(VerificationRun).filter(VerificationRun.user_id == current_user.id)
        if args.get("circuit_id") or args.get("circuit_name"):
            circuit = _resolve_owned_circuit(
                db,
                current_user.id,
                circuit_id=args.get("circuit_id"),
                circuit_name=args.get("circuit_name"),
            )
            query = query.filter(VerificationRun.circuit_id == circuit.id)
        if args.get("run_type"):
            query = query.filter(VerificationRun.run_type == str(args["run_type"]))
        status_filter = "all"
        if args.get("passed_only"):
            query = query.filter(VerificationRun.passed.is_(True))
            status_filter = "passed"
        elif args.get("failed_only"):
            query = query.filter(VerificationRun.passed.is_(False))
            status_filter = "failed"
        ui_actions_out.append(
            {
                "type": "filter_history",
                "payload": {
                    "status": status_filter,
                    "run_type": str(args.get("run_type") or ""),
                    "circuit_id": str(args.get("circuit_id") or ""),
                },
            }
        )

        sort_by = str(args.get("sort_by") or "created_at")
        if sort_by == "execution_time_ms":
            query = query.order_by(VerificationRun.execution_time_ms.desc())
        else:
            query = query.order_by(VerificationRun.created_at.desc())

        limit = min(100, max(1, int(args.get("limit") or 20)))
        runs = query.limit(limit).all()

        cids = {r.circuit_id for r in runs}
        names = {}
        if cids:
            names = {
                c.id: c.name
                for c in db.query(Circuit).filter(Circuit.id.in_(cids)).all()
            }

        reports = (
            db.query(ReportRecord)
            .filter(ReportRecord.user_id == current_user.id)
            .order_by(ReportRecord.created_at.desc())
            .limit(10)
            .all()
        )
        return {
            "runs": [
                {
                    "id": r.id,
                    "circuit_id": r.circuit_id,
                    "circuit_name": names.get(r.circuit_id, "Circuit"),
                    "run_type": r.run_type,
                    "passed": r.passed,
                    "summary": r.summary,
                    "execution_time_ms": r.execution_time_ms,
                    "created_at": r.created_at.isoformat(),
                }
                for r in runs
            ],
            "recent_reports": [
                {
                    "id": rep.id,
                    "circuit_id": rep.circuit_id,
                    "title": rep.title,
                    "file_name": rep.file_name,
                    "created_at": rep.created_at.isoformat(),
                }
                for rep in reports
            ],
        }

    if tool_name == "get_user_and_agent_settings":
        settings_row = get_or_create_agent_settings(db, current_user.id)
        return {
            "user": {
                "username": current_user.username,
                "email": current_user.email,
                "full_name": current_user.full_name,
                "is_active": current_user.is_active,
            },
            "agent_settings": {
                "agent_name": settings_row.agent_name,
                "voice_accent": settings_row.voice_accent,
                "speaking_speed": settings_row.speaking_speed,
                "personality": settings_row.personality,
                "language": settings_row.language,
                "wake_word_enabled": settings_row.wake_word_enabled,
                "auto_respond": settings_row.auto_respond,
                "memory_enabled": settings_row.memory_enabled,
                "is_available": settings_row.is_available,
            },
        }

    if tool_name == "update_agent_settings":
        settings_row = get_or_create_agent_settings(db, current_user.id)
        updatable = (
            "agent_name",
            "voice_accent",
            "speaking_speed",
            "personality",
            "custom_personality_prompt",
            "language",
            "wake_word_enabled",
            "auto_respond",
            "memory_enabled",
        )
        changed: Dict[str, Any] = {}
        for field in updatable:
            if args.get(field) is not None:
                val = args[field]
                if field == "agent_name":
                    val = str(val).strip()
                    if not val:
                        raise LogicDetectiveError("Agent name cannot be empty.")
                elif field == "speaking_speed":
                    val = max(0.5, min(2.0, float(val)))
                setattr(settings_row, field, val)
                changed[field] = val
        db.add(settings_row)
        db.commit()
        db.refresh(settings_row)
        ui_actions_out.append({"type": "refresh_agent_settings", "payload": changed})
        return {
            "updated": changed,
            "current_agent_name": settings_row.agent_name,
            "language": settings_row.language,
            "speaking_speed": settings_row.speaking_speed,
        }

    if tool_name == "save_user_memory":
        settings_row = get_or_create_agent_settings(db, current_user.id)
        if not settings_row.memory_enabled:
            return {
                "saved": False,
                "reason": "Long-term memory is currently disabled in the user's Agent Settings.",
            }
        mkey = str(args.get("memory_key") or "preference").strip()[:120]
        mval = str(args.get("memory_value") or "").strip()[:2000]
        if not mval:
            raise LogicDetectiveError("memory_value cannot be empty.")
        mcat = str(args.get("category") or "preference").strip()[:50]
        existing = (
            db.query(AgentMemory)
            .filter(
                AgentMemory.user_id == current_user.id,
                AgentMemory.memory_key == mkey,
            )
            .first()
        )
        if existing:
            existing.memory_value = mval
            existing.category = mcat
            db.add(existing)
            db.commit()
            db.refresh(existing)
            mem = existing
        else:
            mem = AgentMemory(
                user_id=current_user.id,
                memory_key=mkey,
                memory_value=mval,
                category=mcat,
            )
            db.add(mem)
            db.commit()
            db.refresh(mem)
        ui_actions_out.append({"type": "refresh_agent_settings", "payload": {}})
        return {"saved": True, "id": mem.id, "memory_key": mem.memory_key, "memory_value": mem.memory_value}

    if tool_name == "explain_website_feature":
        topic = str(args.get("topic") or "overview").lower()
        guides = {
            "designer": "The Drag-and-Drop Logic Designer uses React Flow for combinational circuits (AND, OR, NOT, NAND, NOR, XOR, XNOR), live signals, truth tables, ATPG, SymPy optimization, and PDFs.",
            "eee_lab": "The EEE Virtual Laboratory supports Resistors, Capacitors, Inductors, Transformers, Sources, Diodes, Zeners, LEDs, BJTs, MOSFETs, Op-Amps, 555 Timers, Buck/Boost/Inverter Power Electronics, DC/Induction Motors, Flip-Flops/Counters, and Virtual DMM/Oscilloscopes powered by Modified Nodal Analysis & Newton-Raphson solvers.",
            "eee_learning": "The Engineering Learning Center offers guided experiments across 11 EEE subjects with theory, formulas, expected calculations, and one-click loading into the EEE Virtual Lab.",
            "oscilloscope": "Place a 2-Channel Oscilloscope or inspect the bottom Oscilloscope tab after Running Simulation to measure Vpp, Vrms, DC offset, frequency, period, FFT THD, and cursor deltas.",
            "simulation": "Live Boolean Simulation toggles primary input pins, and EEE MNA Simulation computes DC Operating Point, AC Bode plots, Transient waveforms, Power Electronics switching, and Machine curves.",
            "truth_table": "The Exhaustive Truth Table Generator evaluates all 2^N input combinations using vectorized NumPy computation and supports one-click CSV export.",
            "fault_simulation": "Faults & ATPG generates SymPy SAT test patterns, compacts vectors via set cover, injects Stuck-at-0, Stuck-at-1, Gate Mutation, and Bridging faults, and plots coverage charts.",
            "optimization": "Boolean Optimization minimizes outputs into DNF or CNF via SymPy, synthesizes an optimized gate netlist you can load onto the canvas, and runs formal SAT equivalence checking.",
            "timing": "Timing & Depth computes topological logic depth, gate distribution, fanout load, and critical-path delay in nanoseconds.",
            "pdf_reports": "Export PDF builds a ReportLab verification audit report containing overview, metrics, truth tables/DC telemetry, SPICE decks, and diagnostics.",
            "voice_agent": "Say your custom wake word (default 'Hey Nova') when voice activation is on, speak naturally or type commands, interrupt speech anytime, and customize name, voice, accent, speed, language, personality, and memory on the AI Agent Settings page.",
        }
        return {
            "topic": topic,
            "explanation": guides.get(
                topic,
                "The platform combines The Logic Detective digital verification suite with the Electrical & Electronics Engineering (EEE) Virtual Laboratory — including MNA/Newton-Raphson circuit simulation, Power Electronics, Electrical Machines, Virtual Oscilloscopes/DMMs, Learning Experiments, and AI Voice Control.",
            ),
        }

    if tool_name == "list_eee_components":
        cat_filter = str(args.get("category") or "").strip().upper()
        q = str(args.get("search") or "").strip().lower()
        items = EEE_CATALOG
        if cat_filter:
            items = [i for i in items if i.category.upper() == cat_filter]
        if q:
            items = [i for i in items if q in i.name.lower() or q in i.type.lower() or q in i.description.lower()]
        return {
            "total": len(items),
            "components": [
                {
                    "type": i.type,
                    "name": i.name,
                    "category": f"{i.category}: {i.category_name}",
                    "support_level": i.support_level,
                    "default_params": i.default_params,
                }
                for i in items[:30]
            ],
        }

    if tool_name == "list_eee_circuits":
        search = args.get("search")
        limit = min(50, max(1, int(args.get("limit") or 25)))
        q = db.query(EEECircuit).filter(EEECircuit.owner_id == current_user.id)
        if search and str(search).strip():
            q = q.filter(EEECircuit.name.ilike(f"%{str(search).strip()}%"))
        rows = q.order_by(EEECircuit.updated_at.desc()).limit(limit).all()
        return {
            "total": len(rows),
            "circuits": [
                {
                    "id": r.id,
                    "name": r.name,
                    "folder": r.folder_name,
                    "domain_mode": r.domain_mode,
                    "components": r.component_count,
                    "wires": r.wire_count,
                }
                for r in rows
            ],
        }

    if tool_name == "build_custom_eee_circuit":
        cdef_dict, default_title, build_note = _build_custom_eee_schematic(args)
        cname = str(args.get("name") or default_title).strip()[:160]
        cdef = EEECircuitDefinition.model_validate(cdef_dict)
        sim_res = run_eee_simulation(cdef)

        row = EEECircuit(
            owner_id=current_user.id,
            folder_name="AI Custom Bench",
            name=cname,
            description=str(args.get("description") or build_note),
            domain_mode=cdef.domain_mode,
            component_count=len(cdef.components),
            wire_count=len(cdef.wires),
            circuit_json=cdef.model_dump(),
            last_summary_json={"is_valid": sim_res.validation.is_valid, "node_count": sim_res.validation.node_count},
        )
        db.add(row)
        db.commit()
        db.refresh(row)

        sim_dump = sim_res.model_dump()
        if args.get("open_in_lab", True):
            ui_actions_out.append(
                {
                    "type": "navigate",
                    "payload": {
                        "path": f"/eee-lab/{row.id}",
                        "state": {"simResult": sim_dump, "title": row.name},
                    },
                }
            )
        ui_actions_out.append(
            {
                "type": "load_eee_circuit_to_canvas",
                "payload": {
                    "circuit_json": cdef.model_dump(),
                    "title": row.name,
                    "eee_circuit_id": row.id,
                    "sim_result": sim_dump,
                },
            }
        )
        ui_actions_out.append(
            {"type": "set_eee_simulation_result", "payload": {"sim_result": sim_dump}}
        )
        return {
            "eee_circuit_id": row.id,
            "name": row.name,
            "design_note": build_note,
            "simulation_summary": _summarize_eee_sim_for_llm(sim_res),
        }

    if tool_name == "update_eee_circuit":
        row: Optional[EEECircuit] = None
        if args.get("eee_circuit_id") or args.get("eee_circuit_name"):
            row = _resolve_owned_eee_circuit(
                db,
                current_user.id,
                circuit_id=args.get("eee_circuit_id"),
                circuit_name=args.get("eee_circuit_name"),
                fallback_circuit_id=fallback_cid,
            )
            cdef_dict = dict(row.circuit_json)
        elif ui_context and ui_context.active_eee_circuit_json:
            cdef_dict = dict(ui_context.active_eee_circuit_json)
            if fallback_cid:
                row = (
                    db.query(EEECircuit)
                    .filter(EEECircuit.id == fallback_cid, EEECircuit.owner_id == current_user.id)
                    .first()
                )
        else:
            row = _resolve_owned_eee_circuit(
                db, current_user.id, fallback_circuit_id=fallback_cid
            )
            cdef_dict = dict(row.circuit_json)

        comps = [dict(c) for c in (cdef_dict.get("components") or [])]
        wires = [dict(w) for w in (cdef_dict.get("wires") or [])]

        for upd in args.get("component_updates") or []:
            cid = str(upd.get("component_id") or "").strip().lower()
            ctype = _normalize_eee_type(str(upd.get("component_type") or ""))
            clabel = str(upd.get("label") or "").strip().lower()
            for c in comps:
                matched = (
                    (cid and str(c.get("id", "")).lower() == cid)
                    or (clabel and str(c.get("label", "")).lower() == clabel)
                    or (ctype and str(c.get("type", "")).lower() == ctype and not cid)
                )
                if matched:
                    if upd.get("label"):
                        c["label"] = str(upd["label"])
                    if isinstance(upd.get("params"), dict):
                        merged = dict(c.get("params") or {})
                        merged.update(upd["params"])
                        c["params"] = merged
                    break

        if args.get("remove_component_id"):
            rem_id = str(args["remove_component_id"])
            comps = [c for c in comps if c.get("id") != rem_id]
            wires = [
                w for w in wires
                if w.get("source_component") != rem_id and w.get("target_component") != rem_id
            ]

        if args.get("add_ground") and not any(c.get("type") == "ground" for c in comps):
            gnd_id = "gnd_ai"
            comps.append({"id": gnd_id, "type": "ground", "label": "GND", "position": {"x": 280, "y": 320}, "params": {}})
            # Connect negative terminal of first source or last component
            src = next((c for c in comps if "voltage" in str(c.get("type")) or c.get("type") in ("battery", "sine_generator")), comps[0] if comps else None)
            if src:
                wires.append({
                    "id": f"w_gnd_{len(wires)+1}",
                    "source_component": str(src["id"]),
                    "source_pin": "n",
                    "target_component": gnd_id,
                    "target_pin": "gnd",
                })

        cdef_dict["components"] = comps
        cdef_dict["wires"] = wires
        cdef = EEECircuitDefinition.model_validate(cdef_dict)
        sim_res = run_eee_simulation(cdef)

        if row is not None:
            row.circuit_json = cdef.model_dump()
            row.component_count = len(cdef.components)
            row.wire_count = len(cdef.wires)
            row.last_summary_json = {"is_valid": sim_res.validation.is_valid, "node_count": sim_res.validation.node_count}
            db.add(row)
            db.commit()
            db.refresh(row)

        sim_dump = sim_res.model_dump()
        ui_actions_out.append(
            {
                "type": "load_eee_circuit_to_canvas",
                "payload": {
                    "circuit_json": cdef.model_dump(),
                    "title": row.name if row else (ui_context.active_circuit_name if ui_context else "EEE Schematic"),
                    "eee_circuit_id": row.id if row else None,
                    "sim_result": sim_dump,
                },
            }
        )
        ui_actions_out.append(
            {"type": "set_eee_simulation_result", "payload": {"sim_result": sim_dump}}
        )
        return {
            "eee_circuit_id": row.id if row else None,
            "name": row.name if row else "Active Canvas",
            "simulation_summary": _summarize_eee_sim_for_llm(sim_res),
        }

    if tool_name == "design_eee_template_circuit":
        tpl = str(args.get("template") or "rc_low_pass").strip().lower()
        sanitized_tpl_args = dict(args)
        if sanitized_tpl_args.get("cutoff_hz") and sanitized_tpl_args.get("c_f") is not None:
            # Guard LLM emitting e.g. c_f=1.59 when intending uF/nF for audio/kHz filters
            try:
                if float(sanitized_tpl_args["cutoff_hz"]) >= 10.0 and float(sanitized_tpl_args["c_f"]) > 0.05:
                    sanitized_tpl_args.pop("c_f", None)
            except (TypeError, ValueError):
                sanitized_tpl_args.pop("c_f", None)
        cdef_dict, default_title, engineering_note = _synthesize_eee_template(tpl, sanitized_tpl_args)
        cname = str(args.get("name") or default_title).strip()[:160]
        cdef = EEECircuitDefinition.model_validate(cdef_dict)
        sim_res = run_eee_simulation(cdef)

        row = EEECircuit(
            owner_id=current_user.id,
            folder_name="AI Synthesized",
            name=cname,
            description=engineering_note,
            domain_mode=cdef.domain_mode,
            component_count=len(cdef.components),
            wire_count=len(cdef.wires),
            circuit_json=cdef.model_dump(),
            last_summary_json={"is_valid": sim_res.validation.is_valid, "node_count": sim_res.validation.node_count},
        )
        db.add(row)
        db.commit()
        db.refresh(row)

        sim_dump = sim_res.model_dump()
        if args.get("open_in_lab", True):
            ui_actions_out.append(
                {
                    "type": "navigate",
                    "payload": {
                        "path": f"/eee-lab/{row.id}",
                        "state": {"simResult": sim_dump, "title": row.name},
                    },
                }
            )
        ui_actions_out.append(
            {
                "type": "load_eee_circuit_to_canvas",
                "payload": {
                    "circuit_json": cdef.model_dump(),
                    "title": row.name,
                    "eee_circuit_id": row.id,
                    "sim_result": sim_dump,
                },
            }
        )
        ui_actions_out.append(
            {"type": "set_eee_simulation_result", "payload": {"sim_result": sim_dump}}
        )
        return {
            "eee_circuit_id": row.id,
            "name": row.name,
            "template": tpl,
            "design_note": engineering_note,
            "simulation_summary": _summarize_eee_sim_for_llm(sim_res),
        }

    if tool_name == "simulate_eee_circuit":
        row: Optional[EEECircuit] = None
        use_live = (
            not args.get("eee_circuit_id")
            and not args.get("eee_circuit_name")
            and ui_context is not None
            and bool(ui_context.active_eee_circuit_json)
        )
        if use_live and ui_context and ui_context.active_eee_circuit_json:
            cdef = EEECircuitDefinition.model_validate(ui_context.active_eee_circuit_json)
            circuit_label = ui_context.active_circuit_name or "Active EEE Canvas"
        else:
            row = _resolve_owned_eee_circuit(
                db,
                current_user.id,
                circuit_id=args.get("eee_circuit_id"),
                circuit_name=args.get("eee_circuit_name"),
                fallback_circuit_id=fallback_cid,
            )
            cdef = EEECircuitDefinition.model_validate(row.circuit_json)
            circuit_label = row.name

        if args.get("mode"):
            cdef.sim_settings.mode = str(args["mode"])  # type: ignore[assignment]
        if args.get("t_stop_s"):
            cdef.sim_settings.t_stop_s = float(args["t_stop_s"])
        if args.get("load_torque_nm") is not None:
            cdef.sim_settings.load_torque_nm = float(args["load_torque_nm"])

        sim_res = run_eee_simulation(cdef)
        sim_dump = sim_res.model_dump()
        if row is not None and not (ui_context and ui_context.current_route.endswith(row.id)):
            ui_actions_out.append(
                {
                    "type": "navigate",
                    "payload": {
                        "path": f"/eee-lab/{row.id}",
                        "state": {"simResult": sim_dump, "title": row.name},
                    },
                }
            )
        ui_actions_out.append(
            {"type": "set_eee_simulation_result", "payload": {"sim_result": sim_dump}}
        )
        target_tab = (
            "diagnostics"
            if not sim_res.validation.is_valid
            else "ac"
            if args.get("mode") == "ac_sweep"
            else "power_machine"
            if args.get("mode") in ("power_electronics", "machine")
            else "dc"
            if args.get("mode") == "dc_op"
            else "oscilloscope"
        )
        ui_actions_out.append({"type": "switch_eee_tab", "payload": {"tab": target_tab}})
        return {
            "eee_circuit_id": row.id if row else (fallback_cid or "live_canvas"),
            "name": circuit_label,
            "simulation_summary": _summarize_eee_sim_for_llm(sim_res),
        }

    if tool_name == "validate_eee_circuit":
        row = None
        use_live = (
            not args.get("eee_circuit_id")
            and not args.get("eee_circuit_name")
            and ui_context is not None
            and bool(ui_context.active_eee_circuit_json)
        )
        if use_live and ui_context and ui_context.active_eee_circuit_json:
            cdef = EEECircuitDefinition.model_validate(ui_context.active_eee_circuit_json)
            circuit_label = ui_context.active_circuit_name or "Active EEE Canvas"
        else:
            row = _resolve_owned_eee_circuit(
                db,
                current_user.id,
                circuit_id=args.get("eee_circuit_id"),
                circuit_name=args.get("eee_circuit_name"),
                fallback_circuit_id=fallback_cid,
            )
            cdef = EEECircuitDefinition.model_validate(row.circuit_json)
            circuit_label = row.name

        sim_res = run_eee_simulation(cdef)
        ui_actions_out.append(
            {"type": "set_eee_simulation_result", "payload": {"sim_result": sim_res.model_dump()}}
        )
        ui_actions_out.append(
            {
                "type": "switch_eee_tab",
                "payload": {"tab": "diagnostics" if sim_res.validation.issues else "dc"},
            }
        )
        return {
            "eee_circuit_id": row.id if row else (fallback_cid or "live_canvas"),
            "name": circuit_label,
            "is_valid": sim_res.validation.is_valid,
            "missing_ground": sim_res.validation.missing_ground,
            "floating_nodes": sim_res.validation.floating_nodes,
            "short_circuits": sim_res.validation.short_circuits,
            "issues": [i.model_dump() for i in sim_res.validation.issues],
        }

    if tool_name == "load_eee_experiment":
        subj = str(args.get("subject") or "").strip().lower()
        exp_id = str(args.get("experiment_id") or "").strip()
        if not exp_id and subj in ("", "general", "all", "overview"):
            ui_actions_out.append({"type": "navigate", "payload": {"path": "/eee-learning"}})
            return {
                "navigated_to": "/eee-learning",
                "experiments": [
                    {"id": e["id"], "subject": e["subject"], "title": e["title"], "difficulty": e["difficulty"]}
                    for e in EEE_CURRICULUM_EXPERIMENTS
                ],
            }

        matches = EEE_CURRICULUM_EXPERIMENTS
        if exp_id:
            matches = [e for e in matches if e["id"] == exp_id]
        elif subj:
            matches = [e for e in matches if subj in e["subject"].lower() or subj in e["title"].lower()]

        if not matches:
            ui_actions_out.append({"type": "navigate", "payload": {"path": "/eee-learning"}})
            return {"navigated_to": "/eee-learning", "available_experiments": [{"id": e["id"], "subject": e["subject"], "title": e["title"]} for e in EEE_CURRICULUM_EXPERIMENTS]}

        chosen = matches[0]
        if args.get("open_in_lab", True):
            cdef = EEECircuitDefinition.model_validate(chosen["circuit_json"])
            sim_res = run_eee_simulation(cdef)
            sim_dump = sim_res.model_dump()
            row = EEECircuit(
                owner_id=current_user.id,
                folder_name=chosen["subject"],
                name=chosen["title"],
                description=chosen["objective"],
                domain_mode=cdef.domain_mode,
                component_count=len(cdef.components),
                wire_count=len(cdef.wires),
                circuit_json=cdef.model_dump(),
                last_summary_json={"is_valid": sim_res.validation.is_valid},
            )
            db.add(row)
            db.commit()
            db.refresh(row)
            ui_actions_out.append(
                {
                    "type": "navigate",
                    "payload": {
                        "path": f"/eee-lab/{row.id}",
                        "state": {"simResult": sim_dump, "title": row.name},
                    },
                }
            )
            ui_actions_out.append(
                {"type": "set_eee_simulation_result", "payload": {"sim_result": sim_dump}}
            )
            return {
                "loaded_circuit_id": row.id,
                "experiment": {"id": chosen["id"], "subject": chosen["subject"], "title": chosen["title"], "expected_results": chosen["expected_results"]},
                "simulation_summary": _summarize_eee_sim_for_llm(sim_res),
            }
        ui_actions_out.append({"type": "navigate", "payload": {"path": "/eee-learning"}})
        ui_actions_out.append(
            {
                "type": "filter_eee_learning",
                "payload": {
                    "subject": chosen["subject"],
                    "experiment_id": chosen["id"],
                    "run_inline": True,
                },
            }
        )
        return {"experiments": [{"id": e["id"], "subject": e["subject"], "title": e["title"]} for e in matches]}

    raise LogicDetectiveError(f"Unknown automation tool '{tool_name}'.")


def _resolve_owned_eee_circuit(
    db: Session,
    user_id: str,
    *,
    circuit_id: Optional[str] = None,
    circuit_name: Optional[str] = None,
    fallback_circuit_id: Optional[str] = None,
) -> EEECircuit:
    if circuit_id and circuit_id.strip():
        row = (
            db.query(EEECircuit)
            .filter(EEECircuit.id == circuit_id.strip(), EEECircuit.owner_id == user_id)
            .first()
        )
        if row is not None:
            return row
    if circuit_name and circuit_name.strip():
        needle = circuit_name.strip()
        row = (
            db.query(EEECircuit)
            .filter(EEECircuit.owner_id == user_id, EEECircuit.name.ilike(f"%{needle}%"))
            .order_by(EEECircuit.updated_at.desc())
            .first()
        )
        if row is not None:
            return row
    if fallback_circuit_id and fallback_circuit_id.strip():
        row = (
            db.query(EEECircuit)
            .filter(EEECircuit.id == fallback_circuit_id.strip(), EEECircuit.owner_id == user_id)
            .first()
        )
        if row is not None:
            return row
    latest = (
        db.query(EEECircuit)
        .filter(EEECircuit.owner_id == user_id)
        .order_by(EEECircuit.updated_at.desc())
        .first()
    )
    if latest is not None:
        return latest
    raise ResourceNotFoundError("EEECircuit", circuit_id or circuit_name or "active")


def _extract_digital_circuit_json(args: Dict[str, Any]) -> Dict[str, Any]:
    """Normalize digital circuit netlist payloads across LLM argument shapes."""
    raw = args.get("circuit_json") or args.get("circuit") or args.get("netlist")
    if isinstance(raw, str):
        try:
            raw = json.loads(raw)
        except json.JSONDecodeError as exc:
            raise LogicDetectiveError(f"Invalid JSON in circuit_json: {exc}") from exc
    if not isinstance(raw, dict):
        if any(k in args for k in ("gates", "inputs", "outputs")):
            raw = {
                "inputs": args.get("inputs") or [],
                "outputs": args.get("outputs") or [],
                "gates": args.get("gates") or [],
            }
        else:
            raise LogicDetectiveError(
                "Missing 'circuit_json' object with 'inputs', 'outputs', and 'gates'."
            )

    ins = [str(x).strip() for x in (raw.get("inputs") or []) if str(x).strip()]
    outs = [str(x).strip() for x in (raw.get("outputs") or []) if str(x).strip()]
    gates_out: List[Dict[str, Any]] = []
    for idx, g in enumerate(raw.get("gates") or []):
        if not isinstance(g, dict):
            continue
        gid = str(g.get("id") or f"G{idx+1}").strip()
        gtype = str(g.get("type") or "AND").strip().upper()
        g_ins = [str(x).strip() for x in (g.get("inputs") or []) if str(x).strip()]
        g_out = str(g.get("output") or (outs[idx] if idx < len(outs) else f"net_{idx+1}")).strip()
        gates_out.append({"id": gid, "type": gtype, "inputs": g_ins, "output": g_out})

    if not outs and gates_out:
        outs = [gates_out[-1]["output"]]
    return {"inputs": ins, "outputs": outs, "gates": gates_out}


_EEE_TYPE_ALIASES = {
    "res": "resistor",
    "variable_resistor": "potentiometer",
    "pot": "potentiometer",
    "rheostat": "potentiometer",
    "cap": "capacitor",
    "electrolytic": "polarized_capacitor",
    "electrolytic_capacitor": "polarized_capacitor",
    "ind": "inductor",
    "coil": "inductor",
    "vdc": "dc_voltage",
    "dc_source": "dc_voltage",
    "voltage_source": "dc_voltage",
    "power_supply": "dc_voltage",
    "vac": "ac_voltage",
    "ac_source": "ac_voltage",
    "sine": "sine_generator",
    "gnd": "ground",
    "earth": "ground",
    "switch": "switch_spst",
    "button": "push_button",
    "lamp": "led",
    "bulb": "led",
    "bjt": "npn_bjt",
    "transistor": "npn_bjt",
    "mosfet": "nmos",
    "fet": "njfet",
    "op_amp": "opamp",
    "operational_amplifier": "opamp",
    "multimeter": "digital_multimeter",
    "dmm": "digital_multimeter",
    "scope": "oscilloscope",
    "555": "timer_555",
    "timer": "timer_555",
}


def _normalize_eee_type(raw_type: str) -> str:
    cleaned = raw_type.strip().lower().replace("-", "_").replace(" ", "_")
    if not cleaned:
        return ""
    if cleaned in EEE_CATALOG_MAP:
        return cleaned
    if cleaned in _EEE_TYPE_ALIASES:
        return _EEE_TYPE_ALIASES[cleaned]
    for key, item in EEE_CATALOG_MAP.items():
        if cleaned in key or cleaned in item.name.lower().replace(" ", "_"):
            return key
    return cleaned


def _build_custom_eee_schematic(
    args: Dict[str, Any],
) -> Tuple[Dict[str, Any], str, str]:
    """Assemble and auto-wire a custom EEE schematic from any requested parts."""
    catalog_dict = EEE_CATALOG_MAP
    raw_comps = args.get("components") or []
    raw_wires = args.get("wires") or []
    domain_mode = str(args.get("domain_mode") or "mixed")

    built_comps: List[Dict[str, Any]] = []
    seen_ids: set[str] = set()
    x_cursor = 260
    for idx, rc in enumerate(raw_comps):
        ctype = _normalize_eee_type(str(rc.get("type") or ""))
        if ctype not in catalog_dict:
            raise LogicDetectiveError(f"Unknown EEE catalog component type '{rc.get('type')}'.")
        cat = catalog_dict[ctype]
        cid = str(rc.get("id") or f"{ctype[:4]}_{idx+1}").strip()
        if cid in seen_ids:
            cid = f"{cid}_{idx+1}"
        seen_ids.add(cid)

        params = dict(cat.default_params)
        if isinstance(rc.get("params"), dict):
            params.update(rc["params"])

        if ctype == "ground":
            pos = {"x": 360, "y": 310}
        elif ctype in ("dc_voltage", "ac_voltage", "battery", "sine_generator"):
            pos = {"x": 90, "y": 150}
        else:
            pos = {"x": x_cursor, "y": 120 + (idx % 2) * 55}
            x_cursor += 175

        built_comps.append(
            {
                "id": cid,
                "type": ctype,
                "label": str(rc.get("label") or f"{cat.spice_prefix}{idx+1} {cat.name.split(' ')[0]}"),
                "position": pos,
                "rotation": 0,
                "params": params,
            }
        )

    # Ensure power source & ground reference exist when building custom analog/DC circuits cleanly
    has_source = any(
        c["type"] in ("dc_voltage", "ac_voltage", "battery", "sine_generator", "square_generator", "dc_current", "ac_current")
        for c in built_comps
    )
    if not has_source and not raw_wires:
        built_comps.insert(
            0,
            {
                "id": "v_src",
                "type": "dc_voltage",
                "label": "Vin (9V)",
                "position": {"x": 90, "y": 150},
                "rotation": 0,
                "params": {"voltage_v": 9.0, "r_internal_ohm": 0.1},
            },
        )

    has_ground = any(c["type"] == "ground" for c in built_comps)
    if not has_ground and not raw_wires:
        built_comps.append(
            {
                "id": "gnd_1",
                "type": "ground",
                "label": "GND",
                "position": {"x": max(260, x_cursor // 2), "y": 320},
                "rotation": 0,
                "params": {},
            }
        )

    wires_out: List[Dict[str, Any]] = []
    if raw_wires:
        for wi, rw in enumerate(raw_wires):
            wires_out.append(
                {
                    "id": f"w_{wi+1}",
                    "source_component": str(rw["source_component"]),
                    "source_pin": str(rw["source_pin"]),
                    "target_component": str(rw["target_component"]),
                    "target_pin": str(rw["target_pin"]),
                    "net_name": rw.get("net_name"),
                }
            )
    else:
        gnd_comp = next((c for c in built_comps if c["type"] == "ground"), None)
        src_comp = next(
            (c for c in built_comps if c["type"] in ("dc_voltage", "ac_voltage", "battery", "sine_generator", "square_generator")),
            None,
        )
        chain_comps = [
            c for c in built_comps
            if c is not gnd_comp and c is not src_comp and c["type"] not in ("oscilloscope", "digital_multimeter", "voltmeter", "wattmeter")
        ]

        if src_comp and gnd_comp:
            src_cat = catalog_dict[src_comp["type"]]
            src_pos = src_cat.pins[0].id
            src_neg = src_cat.pins[1].id if len(src_cat.pins) > 1 else "n"
            wires_out.append(
                {
                    "id": f"w_{len(wires_out)+1}",
                    "source_component": src_comp["id"],
                    "source_pin": src_neg,
                    "target_component": gnd_comp["id"],
                    "target_pin": "gnd",
                }
            )
            prev_comp_id = src_comp["id"]
            prev_pin = src_pos
            net_idx = 1
            for item in chain_comps:
                cat = catalog_dict[item["type"]]
                if item["type"] == "potentiometer":
                    # Top-to-wiper series variable resistor + bottom terminal grounded as divider
                    wires_out.append(
                        {
                            "id": f"w_{len(wires_out)+1}",
                            "source_component": prev_comp_id,
                            "source_pin": prev_pin,
                            "target_component": item["id"],
                            "target_pin": "a",
                            "net_name": f"N{net_idx}",
                        }
                    )
                    wires_out.append(
                        {
                            "id": f"w_{len(wires_out)+1}",
                            "source_component": item["id"],
                            "source_pin": "b",
                            "target_component": gnd_comp["id"],
                            "target_pin": "gnd",
                        }
                    )
                    prev_comp_id = item["id"]
                    prev_pin = "w"
                    net_idx += 1
                elif len(cat.pins) >= 2:
                    in_pin = cat.pins[0].id
                    out_pin = cat.pins[1].id
                    wires_out.append(
                        {
                            "id": f"w_{len(wires_out)+1}",
                            "source_component": prev_comp_id,
                            "source_pin": prev_pin,
                            "target_component": item["id"],
                            "target_pin": in_pin,
                            "net_name": f"N{net_idx}",
                        }
                    )
                    prev_comp_id = item["id"]
                    prev_pin = out_pin
                    net_idx += 1

            # Close loop back to ground on final node (for parallel capacitor shunt or series load)
            if prev_comp_id != src_comp["id"]:
                wires_out.append(
                    {
                        "id": f"w_{len(wires_out)+1}",
                        "source_component": prev_comp_id,
                        "source_pin": prev_pin,
                        "target_component": gnd_comp["id"],
                        "target_pin": "gnd",
                    }
                )

    part_names = ", ".join(c["type"] for c in built_comps if c["type"] != "ground")
    title = f"Custom Circuit ({part_names[:42]})"
    note = f"Assembled custom schematic with {len(built_comps)} component(s) ({part_names}) and {len(wires_out)} wire connection(s)."
    return (
        {
            "domain_mode": domain_mode,
            "components": built_comps,
            "wires": wires_out,
            "sim_settings": {"mode": "all", "t_stop_s": 0.02, "t_step_s": 0.0001},
        },
        title,
        note,
    )


def _synthesize_eee_template(
    tpl: str, args: Dict[str, Any]
) -> Tuple[Dict[str, Any], str, str]:
    """Build exact physics-sized schematic definitions for EEE assistant commands."""
    if tpl == "rc_low_pass":
        fc = max(1.0, float(args.get("cutoff_hz") or 1000.0))
        r_val = max(10.0, float(args.get("r1_ohm") or 1000.0))
        c_val = float(args.get("c_f") or (1.0 / (2.0 * math.pi * fc * r_val)))
        vamp = float(args.get("vin_v") or 5.0)
        return (
            {
                "domain_mode": "analog",
                "components": [
                    {"id": "vin", "type": "sine_generator", "label": f"Vin ({vamp:g}V)", "position": {"x": 80, "y": 150}, "params": {"amplitude_v": vamp, "frequency_hz": fc}},
                    {"id": "r1", "type": "resistor", "label": f"R1 ({r_val:g}Ω)", "position": {"x": 270, "y": 100}, "params": {"resistance_ohm": r_val}},
                    {"id": "c1", "type": "capacitor", "label": f"C1 ({c_val*1e9:.1f}nF)", "position": {"x": 470, "y": 180}, "rotation": 90, "params": {"capacitance_f": c_val}},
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
                "sim_settings": {"mode": "all", "t_stop_s": min(0.05, 5.0 / fc), "t_step_s": max(1e-6, (5.0 / fc) / 250.0), "f_start_hz": max(1.0, fc / 100.0), "f_stop_hz": fc * 100.0, "probe_out_node": "Vout"},
            },
            f"RC Low-Pass Filter (fc={fc:g} Hz)",
            f"Synthesized R={r_val:g}Ω and C={c_val*1e9:.2f}nF so cutoff frequency fc = 1/(2πRC) = {fc:g} Hz.",
        )

    if tpl == "rc_high_pass":
        fc = max(1.0, float(args.get("cutoff_hz") or 1000.0))
        r_val = max(10.0, float(args.get("r1_ohm") or 1000.0))
        c_val = float(args.get("c_f") or (1.0 / (2.0 * math.pi * fc * r_val)))
        return (
            {
                "domain_mode": "analog",
                "components": [
                    {"id": "vin", "type": "sine_generator", "label": "Vin", "position": {"x": 80, "y": 150}, "params": {"amplitude_v": 5.0, "frequency_hz": fc}},
                    {"id": "c1", "type": "capacitor", "label": f"C1 ({c_val*1e9:.1f}nF)", "position": {"x": 270, "y": 100}, "params": {"capacitance_f": c_val}},
                    {"id": "r1", "type": "resistor", "label": f"R1 ({r_val:g}Ω)", "position": {"x": 470, "y": 180}, "rotation": 90, "params": {"resistance_ohm": r_val}},
                    {"id": "scope", "type": "oscilloscope", "label": "Scope", "position": {"x": 650, "y": 150}, "params": {}},
                    {"id": "gnd", "type": "ground", "label": "GND", "position": {"x": 270, "y": 310}, "params": {}},
                ],
                "wires": [
                    {"id": "w1", "source_component": "vin", "source_pin": "p", "target_component": "c1", "target_pin": "p", "net_name": "Vin"},
                    {"id": "w2", "source_component": "c1", "source_pin": "n", "target_component": "r1", "target_pin": "p", "net_name": "Vout"},
                    {"id": "w3", "source_component": "vin", "source_pin": "p", "target_component": "scope", "target_pin": "ch1"},
                    {"id": "w4", "source_component": "r1", "source_pin": "p", "target_component": "scope", "target_pin": "ch2"},
                    {"id": "w5", "source_component": "vin", "source_pin": "n", "target_component": "gnd", "target_pin": "gnd"},
                    {"id": "w6", "source_component": "r1", "source_pin": "n", "target_component": "gnd", "target_pin": "gnd"},
                    {"id": "w7", "source_component": "scope", "source_pin": "gnd", "target_component": "gnd", "target_pin": "gnd"},
                ],
                "sim_settings": {"mode": "all", "t_stop_s": min(0.05, 5.0 / fc), "t_step_s": max(1e-6, (5.0 / fc) / 250.0), "probe_out_node": "Vout"},
            },
            f"RC High-Pass Filter (fc={fc:g} Hz)",
            f"Series C={c_val*1e9:.2f}nF into shunt R={r_val:g}Ω for high-pass cutoff fc = {fc:g} Hz.",
        )

    if tpl == "bridge_rectifier":
        vrms = max(1.0, float(args.get("vac_rms_v") or 12.0))
        vpeak = round(vrms * math.sqrt(2.0), 3)
        c_val = float(args.get("c_f") or 470e-6)
        r_load = max(10.0, float(args.get("r1_ohm") or 1000.0))
        return (
            {
                "domain_mode": "power",
                "components": [
                    {"id": "vac", "type": "ac_voltage", "label": f"{vrms:g}V RMS AC", "position": {"x": 80, "y": 150}, "params": {"amplitude_v": vpeak, "frequency_hz": 50.0}},
                    {"id": "br1", "type": "bridge_rectifier", "label": "Full Bridge", "position": {"x": 290, "y": 140}, "params": {}},
                    {"id": "cfilt", "type": "polarized_capacitor", "label": "C_filter", "position": {"x": 510, "y": 120}, "rotation": 90, "params": {"capacitance_f": c_val}},
                    {"id": "rload", "type": "resistor", "label": "R_load", "position": {"x": 670, "y": 120}, "rotation": 90, "params": {"resistance_ohm": r_load}},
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
            },
            f"Full-Wave Bridge Rectifier ({vrms:g}V AC)",
            f"4-diode full-wave bridge powered by {vrms:g}V RMS ({vpeak:g}V peak) 50Hz AC with {c_val*1e6:g}µF filter.",
        )

    if tpl == "half_wave_rectifier":
        vrms = max(1.0, float(args.get("vac_rms_v") or 12.0))
        vpeak = round(vrms * math.sqrt(2.0), 3)
        return (
            {
                "domain_mode": "power",
                "components": [
                    {"id": "vac", "type": "ac_voltage", "label": f"{vrms:g}V AC", "position": {"x": 80, "y": 150}, "params": {"amplitude_v": vpeak, "frequency_hz": 50.0}},
                    {"id": "d1", "type": "diode", "label": "D1 1N4007", "position": {"x": 270, "y": 100}, "params": {}},
                    {"id": "rload", "type": "resistor", "label": "R_load", "position": {"x": 470, "y": 180}, "rotation": 90, "params": {"resistance_ohm": float(args.get("r1_ohm") or 1000.0)}},
                    {"id": "scope", "type": "oscilloscope", "label": "Scope", "position": {"x": 650, "y": 150}, "params": {}},
                    {"id": "gnd", "type": "ground", "label": "GND", "position": {"x": 270, "y": 310}, "params": {}},
                ],
                "wires": [
                    {"id": "w1", "source_component": "vac", "source_pin": "p", "target_component": "d1", "target_pin": "p", "net_name": "V_AC"},
                    {"id": "w2", "source_component": "d1", "source_pin": "n", "target_component": "rload", "target_pin": "p", "net_name": "V_out"},
                    {"id": "w3", "source_component": "d1", "source_pin": "n", "target_component": "scope", "target_pin": "ch1"},
                    {"id": "w4", "source_component": "vac", "source_pin": "p", "target_component": "scope", "target_pin": "ch2"},
                    {"id": "w5", "source_component": "vac", "source_pin": "n", "target_component": "gnd", "target_pin": "gnd"},
                    {"id": "w6", "source_component": "rload", "source_pin": "n", "target_component": "gnd", "target_pin": "gnd"},
                    {"id": "w7", "source_component": "scope", "source_pin": "gnd", "target_component": "gnd", "target_pin": "gnd"},
                ],
                "sim_settings": {"mode": "transient", "t_stop_s": 0.04, "t_step_s": 0.0002, "probe_out_node": "V_out"},
            },
            f"Half-Wave Rectifier ({vrms:g}V AC)",
            f"Single diode half-wave rectifier fed by {vrms:g}V RMS AC.",
        )

    if tpl == "voltage_divider":
        vin = float(args.get("vin_v") or 12.0)
        r1 = max(1.0, float(args.get("r1_ohm") or 1000.0))
        r2 = max(1.0, float(args.get("r2_ohm") or 2000.0))
        return (
            {
                "domain_mode": "analog",
                "components": [
                    {"id": "v1", "type": "dc_voltage", "label": f"Vin ({vin:g}V)", "position": {"x": 80, "y": 140}, "params": {"voltage_v": vin}},
                    {"id": "r1", "type": "resistor", "label": f"R1 ({r1:g}Ω)", "position": {"x": 260, "y": 80}, "params": {"resistance_ohm": r1}},
                    {"id": "r2", "type": "resistor", "label": f"R2 ({r2:g}Ω)", "position": {"x": 450, "y": 180}, "rotation": 90, "params": {"resistance_ohm": r2}},
                    {"id": "dmm", "type": "digital_multimeter", "label": "DMM", "position": {"x": 640, "y": 150}, "params": {"mode": "dc_v"}},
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
                "sim_settings": {"mode": "all", "probe_out_node": "Vout"},
            },
            f"Voltage Divider ({vin:g}V)",
            f"Divider with R1={r1:g}Ω and R2={r2:g}Ω yielding Vout = {vin*r2/(r1+r2):.3f}V.",
        )

    if tpl == "zener_regulator":
        vin = max(3.0, float(args.get("vin_v") or 12.0))
        vz = max(1.8, float(args.get("v_zener_v") or 5.1))
        rs = max(10.0, float(args.get("r1_ohm") or 220.0))
        rl = max(50.0, float(args.get("r2_ohm") or 1000.0))
        return (
            {
                "domain_mode": "analog",
                "components": [
                    {"id": "v1", "type": "dc_voltage", "label": f"Vin ({vin:g}V)", "position": {"x": 80, "y": 140}, "params": {"voltage_v": vin}},
                    {"id": "rs", "type": "resistor", "label": f"Rs ({rs:g}Ω)", "position": {"x": 260, "y": 90}, "params": {"resistance_ohm": rs}},
                    {"id": "zd", "type": "zener_diode", "label": f"Zener {vz:g}V", "position": {"x": 450, "y": 170}, "rotation": 90, "params": {"vz_v": vz}},
                    {"id": "rl", "type": "resistor", "label": f"R_load ({rl:g}Ω)", "position": {"x": 620, "y": 170}, "rotation": 90, "params": {"resistance_ohm": rl}},
                    {"id": "gnd", "type": "ground", "label": "GND", "position": {"x": 400, "y": 310}, "params": {}},
                ],
                "wires": [
                    {"id": "w1", "source_component": "v1", "source_pin": "p", "target_component": "rs", "target_pin": "p", "net_name": "Vin"},
                    {"id": "w2", "source_component": "rs", "source_pin": "n", "target_component": "zd", "target_pin": "n", "net_name": "Vreg"},
                    {"id": "w3", "source_component": "zd", "source_pin": "n", "target_component": "rl", "target_pin": "p"},
                    {"id": "w4", "source_component": "zd", "source_pin": "p", "target_component": "gnd", "target_pin": "gnd"},
                    {"id": "w5", "source_component": "rl", "source_pin": "n", "target_component": "gnd", "target_pin": "gnd"},
                    {"id": "w6", "source_component": "v1", "source_pin": "n", "target_component": "gnd", "target_pin": "gnd"},
                ],
                "sim_settings": {"mode": "dc_op", "probe_out_node": "Vreg"},
            },
            f"Zener Regulator ({vz:g}V)",
            f"Reverse-biased Zener diode clamp regulating near {vz:g}V from {vin:g}V source.",
        )

    if tpl in ("inverting_amp", "non_inverting_amp"):
        gain = abs(float(args.get("gain") or 5.0))
        rin = 1000.0
        rf = gain * rin if tpl == "inverting_amp" else max(1.0, gain - 1.0) * rin
        return (
            {
                "domain_mode": "analog",
                "components": [
                    {"id": "vin", "type": "sine_generator", "label": "Vin (1V pk)", "position": {"x": 80, "y": 150}, "params": {"amplitude_v": 1.0, "frequency_hz": 500.0}},
                    {"id": "amp1", "type": tpl, "label": f"OpAmp ({'-' if tpl=='inverting_amp' else '+'}{gain:g}x)", "position": {"x": 320, "y": 140}, "params": {"rin_ohm": rin, "rg_ohm": rin, "rf_ohm": rf, "v_rail_v": 15.0}},
                    {"id": "rl", "type": "resistor", "label": "R_load 10k", "position": {"x": 540, "y": 180}, "rotation": 90, "params": {"resistance_ohm": 10000.0}},
                    {"id": "scope", "type": "oscilloscope", "label": "Scope", "position": {"x": 700, "y": 140}, "params": {}},
                    {"id": "gnd", "type": "ground", "label": "GND", "position": {"x": 320, "y": 310}, "params": {}},
                ],
                "wires": [
                    {"id": "w1", "source_component": "vin", "source_pin": "p", "target_component": "amp1", "target_pin": "in", "net_name": "Vin"},
                    {"id": "w2", "source_component": "amp1", "source_pin": "out", "target_component": "rl", "target_pin": "p", "net_name": "Vout"},
                    {"id": "w3", "source_component": "vin", "source_pin": "p", "target_component": "scope", "target_pin": "ch1"},
                    {"id": "w4", "source_component": "amp1", "source_pin": "out", "target_component": "scope", "target_pin": "ch2"},
                    {"id": "w5", "source_component": "vin", "source_pin": "n", "target_component": "gnd", "target_pin": "gnd"},
                    {"id": "w6", "source_component": "amp1", "source_pin": "gnd", "target_component": "gnd", "target_pin": "gnd"},
                    {"id": "w7", "source_component": "rl", "source_pin": "n", "target_component": "gnd", "target_pin": "gnd"},
                    {"id": "w8", "source_component": "scope", "source_pin": "gnd", "target_component": "gnd", "target_pin": "gnd"},
                ],
                "sim_settings": {"mode": "all", "t_stop_s": 0.006, "t_step_s": 0.00003, "probe_out_node": "Vout"},
            },
            f"{'Inverting' if tpl == 'inverting_amp' else 'Non-Inverting'} Amplifier (Gain={gain:g})",
            f"Feedback stage sized for |Gain|={gain:g}.",
        )

    if tpl in ("buck_converter", "boost_converter", "buck_boost_converter"):
        vin = float(args.get("vin_v") or (24.0 if tpl == "buck_converter" else 12.0))
        duty = float(args.get("duty_cycle_pct") or 50.0)
        return (
            {
                "domain_mode": "power",
                "components": [
                    {
                        "id": "conv1",
                        "type": tpl,
                        "label": tpl.replace("_", " ").title(),
                        "position": {"x": 300, "y": 160},
                        "params": {"vin_v": vin, "duty_cycle_pct": duty, "f_sw_hz": 20000.0, "l_h": 330e-6, "c_f": 100e-6, "r_load_ohm": float(args.get("r1_ohm") or 12.0)},
                    }
                ],
                "wires": [],
                "sim_settings": {"mode": "power_electronics"},
            },
            f"{tpl.replace('_', ' ').title()} ({vin:g}V, D={duty:g}%)",
            f"Switched-mode {tpl} operating at 20 kHz, D={duty:g}%, Vin={vin:g}V.",
        )

    if tpl == "inverter_spwm":
        return (
            {
                "domain_mode": "power",
                "components": [
                    {"id": "inv1", "type": "dc_ac_inverter", "label": "SPWM Inverter", "position": {"x": 300, "y": 160}, "params": {"vdc_v": float(args.get("vin_v") or 48.0), "mod_index": 0.85, "f_out_hz": 50.0}}
                ],
                "wires": [],
                "sim_settings": {"mode": "power_electronics"},
            },
            "Single-Phase SPWM Inverter",
            "DC-to-AC bipolar SPWM full bridge with LC output filter.",
        )

    if tpl == "controlled_rectifier":
        return (
            {
                "domain_mode": "power",
                "components": [
                    {"id": "scr1", "type": "controlled_rectifier", "label": "SCR Bridge", "position": {"x": 300, "y": 160}, "params": {"firing_angle_deg": 45.0}}
                ],
                "wires": [],
                "sim_settings": {"mode": "power_electronics"},
            },
            "Phase-Controlled SCR Rectifier",
            "Thyristor controlled bridge with 45-deg firing angle.",
        )

    # Match remaining templates cleanly against curriculum definitions
    fallback_map = {
        "rlc_series": "exp_rlc_resonance",
        "dc_motor": "exp_dc_motor_control",
        "induction_motor": "exp_induction_motor",
        "counter_4bit": "exp_seq_counter",
    }
    target_exp_id = fallback_map.get(tpl, "exp_voltage_divider")
    exp = next((e for e in EEE_CURRICULUM_EXPERIMENTS if e["id"] == target_exp_id), EEE_CURRICULUM_EXPERIMENTS[0])
    return dict(exp["circuit_json"]), exp["title"], exp["objective"]


def _summarize_eee_sim_for_llm(sim: Any) -> Dict[str, Any]:
    out: Dict[str, Any] = {
        "is_valid": sim.validation.is_valid,
        "issues": [f"[{i.severity}] {i.message} ({i.suggestion})" for i in sim.validation.issues[:8]],
        "auto_topology": [{"type": t.detected_type, "summary": t.summary, "equations": t.equations, "theory": t.theoretical_metrics} for t in sim.auto_topology],
    }
    if sim.dc_op:
        out["dc_op"] = {
            "node_voltages": sim.dc_op.node_voltages,
            "total_power_supplied_w": sim.dc_op.total_power_supplied_w,
            "total_power_dissipated_w": sim.dc_op.total_power_dissipated_w,
            "components": [
                {
                    "label": c.label,
                    "type": c.type,
                    "voltage_drop_v": c.voltage_drop_v,
                    "current_a": c.current_a,
                    "power_w": c.power_w,
                    "region": c.operating_region,
                    "overloaded": c.overloaded,
                }
                for c in sim.dc_op.components
            ],
        }
    if sim.ac_sweep:
        out["ac_sweep"] = {
            "max_gain_db": sim.ac_sweep.max_gain_db,
            "cutoff_3db_hz": sim.ac_sweep.cutoff_3db_hz,
            "resonance_hz": sim.ac_sweep.resonance_hz,
        }
    if sim.instruments:
        out["instruments"] = [
            {
                "label": ins.label,
                "value": f"{ins.primary_value} {ins.unit}",
                "oscilloscope_stats": [s.model_dump() for s in ins.oscilloscope_stats],
            }
            for ins in sim.instruments
        ]
    if sim.power_electronics and sim.power_electronics.get("primary"):
        pr = dict(sim.power_electronics["primary"])
        pr.pop("traces", None)
        pr.pop("time_s", None)
        out["power_electronics"] = pr
    if sim.machine_analysis and sim.machine_analysis.get("primary"):
        mr = dict(sim.machine_analysis["primary"])
        mr.pop("traces", None)
        mr.pop("time_s", None)
        mr.pop("curve_rpm", None)
        mr.pop("curve_torque_nm", None)
        out["machine"] = mr
    if sim.advanced_analysis:
        out["advanced"] = {
            "thd_pct": sim.advanced_analysis.thd_pct,
            "noise_uv_rms": sim.advanced_analysis.estimated_thermal_noise_uv_rms,
            "efficiency_pct": sim.advanced_analysis.efficiency_pct,
            "sensitivities": sim.advanced_analysis.sensitivities[:5],
        }
    return out
