from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field

EEEDomainMode = Literal["mixed", "analog", "power", "machine", "digital"]
EEESupportLevel = Literal[
    "full_spice_mna",
    "mixed_signal_behavioral",
    "mathematical_macromodel",
    "educational_approximation",
]
EEESimMode = Literal[
    "dc_op",
    "dc_sweep",
    "ac_sweep",
    "transient",
    "power_electronics",
    "machine",
    "digital_sequential",
    "all",
]


class EEEPinSpec(BaseModel):
    id: str
    label: str
    role: str = "terminal"


class EEERatingsSpec(BaseModel):
    max_voltage_v: Optional[float] = None
    max_current_a: Optional[float] = None
    max_power_w: Optional[float] = None


class EEECatalogItem(BaseModel):
    type: str
    name: str
    category: str
    category_name: str
    description: str
    pins: List[EEEPinSpec]
    default_params: Dict[str, Any] = Field(default_factory=dict)
    ratings: EEERatingsSpec = Field(default_factory=EEERatingsSpec)
    spice_prefix: str = "X"
    support_level: EEESupportLevel
    model_notes: str


class EEEComponentSpec(BaseModel):
    id: str = Field(..., min_length=1, max_length=80)
    type: str = Field(..., min_length=1, max_length=64)
    label: str = Field(default="", max_length=80)
    position: Dict[str, float] = Field(default_factory=lambda: {"x": 100.0, "y": 100.0})
    rotation: int = Field(default=0)
    params: Dict[str, Any] = Field(default_factory=dict)
    state: Dict[str, Any] = Field(default_factory=dict)


class EEEWireSpec(BaseModel):
    id: str = Field(..., min_length=1, max_length=80)
    source_component: str = Field(..., min_length=1, max_length=80)
    source_pin: str = Field(..., min_length=1, max_length=40)
    target_component: str = Field(..., min_length=1, max_length=80)
    target_pin: str = Field(..., min_length=1, max_length=40)
    net_name: Optional[str] = None


class EEESimulationSettings(BaseModel):
    mode: EEESimMode = "all"
    t_stop_s: float = Field(default=0.05, gt=1e-7, le=60.0)
    t_step_s: float = Field(default=0.0002, gt=1e-8, le=1.0)
    f_start_hz: float = Field(default=10.0, gt=0.01, le=1e8)
    f_stop_hz: float = Field(default=100000.0, gt=0.1, le=1e9)
    points_per_decade: int = Field(default=12, ge=3, le=60)
    sweep_component_id: Optional[str] = None
    sweep_param: str = "voltage_v"
    sweep_start: float = 0.0
    sweep_stop: float = 12.0
    sweep_steps: int = Field(default=25, ge=2, le=200)
    probe_node: Optional[str] = None
    probe_out_node: Optional[str] = None
    ambient_temp_c: float = 25.0
    load_torque_nm: float = Field(default=5.0, ge=0.0, le=5000.0)
    clock_cycles: int = Field(default=16, ge=2, le=64)
    include_advanced_analysis: bool = True


class EEECircuitDefinition(BaseModel):
    domain_mode: EEEDomainMode = "mixed"
    components: List[EEEComponentSpec] = Field(default_factory=list)
    wires: List[EEEWireSpec] = Field(default_factory=list)
    sim_settings: EEESimulationSettings = Field(default_factory=EEESimulationSettings)


class EEEValidationIssue(BaseModel):
    severity: Literal["error", "warning", "info"]
    code: str
    component_id: Optional[str] = None
    message: str
    suggestion: str = ""


class EEEValidationResponse(BaseModel):
    is_valid: bool
    issues: List[EEEValidationIssue] = Field(default_factory=list)
    floating_nodes: List[str] = Field(default_factory=list)
    short_circuits: List[str] = Field(default_factory=list)
    missing_ground: bool = False
    node_count: int = 0
    net_map: Dict[str, str] = Field(default_factory=dict)
    pin_node_map: Dict[str, str] = Field(default_factory=dict)
    spice_netlist: str = ""
    ngspice_available: bool = False


class EEEComponentTelemetry(BaseModel):
    component_id: str
    type: str
    label: str
    voltage_drop_v: float = 0.0
    current_a: float = 0.0
    conventional_current_dir: str = "p -> n"
    electron_flow_dir: str = "n -> p"
    power_w: float = 0.0
    operating_region: str = "normal"
    overloaded: bool = False
    limit_warning: Optional[str] = None
    support_level: str = "full_spice_mna"
    extra: Dict[str, Any] = Field(default_factory=dict)


class EEEDcOpResult(BaseModel):
    converged: bool = True
    iterations: int = 0
    node_voltages: Dict[str, float] = Field(default_factory=dict)
    components: List[EEEComponentTelemetry] = Field(default_factory=list)
    total_power_supplied_w: float = 0.0
    total_power_dissipated_w: float = 0.0


class EEEDcSweepResult(BaseModel):
    component_id: str
    param: str
    sweep_values: List[float] = Field(default_factory=list)
    node_traces: Dict[str, List[float]] = Field(default_factory=dict)
    current_traces: Dict[str, List[float]] = Field(default_factory=dict)


class EEEAcSweepResult(BaseModel):
    input_node: str
    output_node: str
    frequencies_hz: List[float] = Field(default_factory=list)
    gain_db: List[float] = Field(default_factory=list)
    phase_deg: List[float] = Field(default_factory=list)
    input_impedance_ohm: List[float] = Field(default_factory=list)
    cutoff_3db_hz: Optional[float] = None
    resonance_hz: Optional[float] = None
    max_gain_db: float = 0.0


class EEETransientResult(BaseModel):
    time_s: List[float] = Field(default_factory=list)
    node_voltages: Dict[str, List[float]] = Field(default_factory=dict)
    component_currents: Dict[str, List[float]] = Field(default_factory=dict)
    component_powers: Dict[str, List[float]] = Field(default_factory=dict)
    method: str = "Trapezoidal + Backward Euler Companion MNA"


class EEEOscilloscopeStats(BaseModel):
    trace_name: str
    v_pp: float = 0.0
    v_rms: float = 0.0
    v_avg: float = 0.0
    v_min: float = 0.0
    v_max: float = 0.0
    frequency_hz: float = 0.0
    period_s: float = 0.0
    thd_pct: float = 0.0


class EEEInstrumentReadout(BaseModel):
    instrument_id: str
    instrument_type: str
    label: str
    mode: str = ""
    primary_value: str = ""
    unit: str = ""
    metrics: Dict[str, Any] = Field(default_factory=dict)
    oscilloscope_stats: List[EEEOscilloscopeStats] = Field(default_factory=list)


class EEETopologyDetection(BaseModel):
    detected_type: str
    confidence: str = "high"
    summary: str
    equations: List[str] = Field(default_factory=list)
    theoretical_metrics: Dict[str, Any] = Field(default_factory=dict)
    simulated_comparison: Dict[str, Any] = Field(default_factory=dict)


class EEEAdvancedAnalysis(BaseModel):
    thd_pct: Optional[float] = None
    fft_frequencies_hz: List[float] = Field(default_factory=list)
    fft_magnitudes_v: List[float] = Field(default_factory=list)
    estimated_thermal_noise_uv_rms: Optional[float] = None
    efficiency_pct: Optional[float] = None
    power_factor: Optional[float] = None
    sensitivities: List[Dict[str, Any]] = Field(default_factory=list)
    transfer_summary: Optional[str] = None


class EEESimulationResponse(BaseModel):
    validation: EEEValidationResponse
    spice_netlist: str
    dc_op: Optional[EEEDcOpResult] = None
    dc_sweep: Optional[EEEDcSweepResult] = None
    ac_sweep: Optional[EEEAcSweepResult] = None
    transient: Optional[EEETransientResult] = None
    power_electronics: Optional[Dict[str, Any]] = None
    machine_analysis: Optional[Dict[str, Any]] = None
    digital_sequential: Optional[Dict[str, Any]] = None
    instruments: List[EEEInstrumentReadout] = Field(default_factory=list)
    auto_topology: List[EEETopologyDetection] = Field(default_factory=list)
    advanced_analysis: Optional[EEEAdvancedAnalysis] = None
    safety_disclaimer: str = (
        "Educational software simulation only. Real hardware safety, thermal derating, "
        "insulation ratings, and protective coordination are NOT guaranteed."
    )
    execution_time_ms: float = 0.0


class EEEProjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    description: str = Field(default="", max_length=1000)


class EEEProjectResponse(BaseModel):
    id: str
    owner_id: str
    name: str
    description: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class EEECircuitCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=160)
    description: str = Field(default="", max_length=2000)
    folder_name: str = Field(default="General Lab", max_length=120)
    project_id: Optional[str] = None
    circuit_json: EEECircuitDefinition


class EEECircuitUpdate(BaseModel):
    name: Optional[str] = Field(default=None, min_length=1, max_length=160)
    description: Optional[str] = Field(default=None, max_length=2000)
    folder_name: Optional[str] = Field(default=None, max_length=120)
    project_id: Optional[str] = None
    is_shared: Optional[bool] = None
    circuit_json: Optional[EEECircuitDefinition] = None


class EEECircuitResponse(BaseModel):
    id: str
    owner_id: str
    project_id: Optional[str] = None
    folder_name: str
    name: str
    description: str
    domain_mode: str
    component_count: int
    wire_count: int
    is_shared: bool
    share_token: str
    circuit_json: EEECircuitDefinition
    last_summary_json: Dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class EEEReportRequest(BaseModel):
    title: str = Field(default="EEE Virtual Lab Simulation Report", max_length=200)
    circuit_name: str = Field(default="Untitled EEE Circuit", max_length=160)
    circuit_json: EEECircuitDefinition
