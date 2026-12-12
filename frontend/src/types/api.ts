export type GateType = "AND" | "OR" | "NOT" | "NAND" | "NOR" | "XOR" | "XNOR";

export interface UserResponse {
  id: string;
  email: string;
  username: string;
  full_name: string;
  is_active: boolean;
  created_at: string;
}

export interface TokenResponse {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user?: UserResponse;
}

export interface AssistantChatTurn {
  role: "user" | "assistant";
  content: string;
}

export interface AssistantChatRequest {
  message: string;
  conversation_id?: string | null;
  history?: AssistantChatTurn[];
  context?: string;
}

export interface AssistantChatResponse {
  reply: string;
  provider: string;
  model: string;
  conversation_id?: string | null;
  execution_time_ms: number;
  created_at: string;
}

export interface AssistantStatusResponse {
  provider: string;
  model: string;
  is_configured: boolean;
  max_message_chars: number;
  timeout_seconds: number;
  configuration_message: string;
}

export interface GateNodeDef {
  id: string;
  type: GateType;
  inputs: string[];
  output?: string | null;
}

export interface CircuitDefinition {
  inputs: string[];
  outputs: string[];
  gates: GateNodeDef[];
}

export interface CircuitValidationResult {
  is_valid: boolean;
  errors: string[];
  warnings: string[];
  topological_order: string[];
  gate_count: number;
  input_count: number;
  output_count: number;
}

export interface CircuitResponse {
  id: string;
  owner_id: string;
  name: string;
  description: string;
  circuit_json: CircuitDefinition;
  input_names: string[];
  output_names: string[];
  gate_count: number;
  logic_depth: number;
  estimated_delay_ns: number;
  is_valid: boolean;
  validation_errors: string[];
  created_at: string;
  updated_at: string;
}

export interface CircuitListResponse {
  total: number;
  items: CircuitResponse[];
}

export interface SimulationTraceItem {
  inputs: Record<string, number>;
  outputs: Record<string, number>;
  node_values: Record<string, number>;
}

export interface SimulateResponse {
  circuit_id: string;
  results: SimulationTraceItem[];
  execution_time_ms: number;
}

export interface TruthTableRow {
  inputs: Record<string, number>;
  outputs: Record<string, number>;
}

export interface TruthTableResponse {
  circuit_id: string;
  input_names: string[];
  output_names: string[];
  total_rows: number;
  rows: TruthTableRow[];
  execution_time_ms: number;
}

export interface ExpectedTruthRow {
  inputs: Record<string, number>;
  expected_outputs: Record<string, number>;
}

export interface VerificationMismatch {
  inputs: Record<string, number>;
  expected: Record<string, number>;
  actual: Record<string, number>;
}

export interface VerifySpecResponse {
  circuit_id: string;
  passed: boolean;
  mode: string;
  total_cases_checked: number;
  passed_cases: number;
  failed_cases: number;
  accuracy_pct: number;
  mismatches: VerificationMismatch[];
  summary: string;
  execution_time_ms: number;
}

export interface OutputEquivalenceDetail {
  output_name: string;
  equivalent: boolean;
  counterexample?: Record<string, number> | null;
  expected_value_at_counterexample?: number | null;
  actual_value_at_counterexample?: number | null;
}

export interface EquivalenceResponse {
  equivalent: boolean;
  checked_outputs: OutputEquivalenceDetail[];
  summary: string;
  execution_time_ms: number;
}

export type FaultModelType =
  | "SA0"
  | "SA1"
  | "GATE_MUTATION"
  | "BRIDGING_AND"
  | "BRIDGING_OR";

export type TestGenStrategy = "atpg" | "exhaustive" | "random";

export interface TestVectorGenResponse {
  circuit_id: string;
  strategy: string;
  original_count: number;
  reduced_count: number;
  reduction_pct: number;
  vectors: Record<string, number>[];
  fault_coverage_pct: number;
  detected_faults: number;
  total_faults: number;
  execution_time_ms: number;
}

export interface FaultDetail {
  fault_id: string;
  fault_type: FaultModelType;
  target: string;
  description: string;
  detected: boolean;
  detecting_vector?: Record<string, number> | null;
  affected_outputs: string[];
}

export interface FaultTypeBreakdown {
  fault_type: string;
  total: number;
  detected: number;
  coverage_pct: floatOrNumber;
}

type floatOrNumber = number;

export interface FaultSimulationResponse {
  simulation_id: string;
  circuit_id: string;
  total_faults: number;
  detected_faults: number;
  undetected_faults: number;
  fault_coverage_pct: number;
  test_vectors_count: number;
  test_vectors_used: Record<string, number>[];
  breakdown_by_type: FaultTypeBreakdown[];
  faults: FaultDetail[];
  execution_time_ms: number;
}

export interface OutputSimplification {
  output_name: string;
  original_expression: string;
  simplified_dnf: string;
  simplified_cnf: string;
  original_literal_count: number;
  simplified_literal_count: number;
  literal_reduction_pct: number;
}

export interface SimplifyResponse {
  circuit_id: string;
  outputs: OutputSimplification[];
  total_original_literals: number;
  total_simplified_literals: number;
  overall_reduction_pct: number;
  simplified_circuit_json: CircuitDefinition;
  simplified_gate_count: number;
  execution_time_ms: number;
}

export interface CriticalPathNode {
  node_id: string;
  node_type: string;
  level: number;
  intrinsic_delay_ns: number;
  fanout: number;
  fanout_delay_ns: number;
  node_delay_ns: number;
  cumulative_arrival_ns: number;
}

export interface TimingAnalysisResponse {
  circuit_id: string;
  gate_count: number;
  logic_depth: number;
  estimated_critical_path_delay_ns: number;
  critical_path: CriticalPathNode[];
  gate_type_distribution: Record<string, number>;
  level_width_distribution: Record<string, number>;
  max_fanout: number;
  average_fanout: number;
  node_timings: CriticalPathNode[];
}

export interface RecentRunSummary {
  id: string;
  circuit_id: string;
  run_type: string;
  passed: boolean | null;
  summary: string;
  execution_time_ms: number;
  created_at: string;
}

export interface AnalyticsOverviewResponse {
  total_circuits: number;
  valid_circuits: number;
  total_verification_runs: number;
  verification_pass_rate_pct: number;
  total_fault_simulations: number;
  average_fault_coverage_pct: number;
  average_gate_count: number;
  average_logic_depth: number;
  average_critical_path_delay_ns: number;
  gate_type_totals: Record<string, number>;
  recent_runs: RecentRunSummary[];
}

export interface CircuitAnalyticsResponse {
  circuit_id: string;
  circuit_name: string;
  gate_count: number;
  logic_depth: number;
  estimated_delay_ns: number;
  total_verification_runs: number;
  passed_verification_runs: number;
  verification_pass_rate_pct: number;
  total_fault_simulations: number;
  latest_fault_coverage_pct: number | null;
  best_fault_coverage_pct: number | null;
  total_reports_generated: number;
  gate_type_distribution: Record<string, number>;
}

export interface VerificationRunHistoryItem {
  id: string;
  circuit_id: string;
  circuit_name: string;
  run_type: string;
  status: string;
  passed: boolean | null;
  summary: string;
  input_payload: Record<string, unknown>;
  result_payload: Record<string, unknown>;
  execution_time_ms: number;
  created_at: string;
}

export interface VerificationRunListResponse {
  total: number;
  items: VerificationRunHistoryItem[];
}

export interface FaultSimulationHistoryItem {
  id: string;
  circuit_id: string;
  total_faults: number;
  detected_faults: number;
  undetected_faults: number;
  fault_coverage_pct: number;
  test_vectors_count: number;
  fault_details: {
    breakdown_by_type?: FaultTypeBreakdown[];
    faults?: FaultDetail[];
  };
  created_at: string;
}

export interface FaultSimulationListResponse {
  total: number;
  items: FaultSimulationHistoryItem[];
}

export interface ReportMetadataResponse {
  id: string;
  circuit_id: string;
  title: string;
  report_type: string;
  file_name: string;
  byte_size: number;
  metadata_json: Record<string, unknown>;
  created_at: string;
}

export interface ReportListResponse {
  total: number;
  items: ReportMetadataResponse[];
}

export type AgentVisualState =
  | "idle"
  | "listening"
  | "processing"
  | "executing"
  | "speaking"
  | "completed"
  | "error";

export interface AgentSettingsResponse {
  id: string;
  user_id: string;
  agent_name: string;
  voice_name: string;
  voice_accent: string;
  speaking_speed: number;
  personality: string;
  custom_personality_prompt: string;
  language: string;
  wake_word_enabled: boolean;
  auto_respond: boolean;
  memory_enabled: boolean;
  is_available: boolean;
  created_at: string;
  updated_at: string;
}

export interface AgentSettingsUpdatePayload {
  agent_name?: string;
  voice_name?: string;
  voice_accent?: string;
  speaking_speed?: number;
  personality?: string;
  custom_personality_prompt?: string;
  language?: string;
  wake_word_enabled?: boolean;
  auto_respond?: boolean;
  memory_enabled?: boolean;
  is_available?: boolean;
}

export interface AgentStatusResponse {
  provider: string;
  model: string;
  is_configured: boolean;
  configuration_message: string;
  agent_available: boolean;
  agent_name: string;
}

export interface AgentConversationResponse {
  id: string;
  user_id: string;
  title: string;
  is_archived: boolean;
  created_at: string;
  updated_at: string;
}

export interface AgentMessageResponse {
  id: string;
  conversation_id: string;
  role: "user" | "assistant" | "system" | "tool";
  content: string;
  input_mode: "text" | "voice";
  tool_calls_json: Array<Record<string, unknown>>;
  ui_actions_json: Array<Record<string, unknown>>;
  created_at: string;
}

export interface AgentMemoryResponse {
  id: string;
  user_id: string;
  memory_key: string;
  memory_value: string;
  category: string;
  created_at: string;
  updated_at: string;
}

export interface AgentExecutionLogResponse {
  id: string;
  user_id: string;
  conversation_id: string | null;
  task_id: string;
  user_command: string;
  planned_steps_json: Array<Record<string, unknown>>;
  tool_name: string;
  tool_args_json: Record<string, unknown>;
  status: string;
  requires_confirmation: boolean;
  confirmation_token: string | null;
  result_summary: string;
  error_message: string;
  execution_time_ms: number;
  created_at: string;
  updated_at: string;
}

export interface AgentUIAction {
  type: string;
  payload: Record<string, unknown>;
}

export interface AgentStepSummary {
  step_number: number;
  tool_name: string;
  status: string;
  summary: string;
  execution_time_ms: number;
}

export interface AgentPendingConfirmation {
  confirmation_token: string;
  tool_name: string;
  action_description: string;
  target_summary: string;
}

export interface AgentCommandResponse {
  task_id: string;
  conversation_id: string;
  status: string;
  reply_text: string;
  spoken_text: string;
  steps: AgentStepSummary[];
  ui_actions: AgentUIAction[];
  pending_confirmations: AgentPendingConfirmation[];
  execution_time_ms: number;
}

export interface AgentConfirmationResponse {
  confirmation_token: string;
  status: string;
  tool_name: string;
  message: string;
  spoken_text: string;
  ui_actions: AgentUIAction[];
}

// ------------------------------------------------------------------
// Electrical & Electronics Engineering (EEE) Virtual Lab Contracts
// ------------------------------------------------------------------

export type EEEDomainMode = "mixed" | "analog" | "power" | "machine" | "digital";
export type EEESupportLevel =
  | "full_spice_mna"
  | "mixed_signal_behavioral"
  | "mathematical_macromodel"
  | "educational_approximation";
export type EEESimMode =
  | "dc_op"
  | "dc_sweep"
  | "ac_sweep"
  | "transient"
  | "power_electronics"
  | "machine"
  | "digital_sequential"
  | "all";

export interface EEEPinSpec {
  id: string;
  label: string;
  role: string;
}

export interface EEERatingsSpec {
  max_voltage_v?: number | null;
  max_current_a?: number | null;
  max_power_w?: number | null;
}

export interface EEECatalogItem {
  type: string;
  name: string;
  category: string;
  category_name: string;
  description: string;
  pins: EEEPinSpec[];
  default_params: Record<string, unknown>;
  ratings: EEERatingsSpec;
  spice_prefix: string;
  support_level: EEESupportLevel;
  model_notes: string;
}

export interface EEECatalogResponse {
  total_components: number;
  categories: Array<{ id: string; name: string }>;
  items: EEECatalogItem[];
}

export interface EEEComponentSpec {
  id: string;
  type: string;
  label: string;
  position: { x: number; y: number };
  rotation?: number;
  params: Record<string, unknown>;
  state?: Record<string, unknown>;
}

export interface EEEWireSpec {
  id: string;
  source_component: string;
  source_pin: string;
  target_component: string;
  target_pin: string;
  net_name?: string | null;
}

export interface EEESimulationSettings {
  mode: EEESimMode;
  t_stop_s: number;
  t_step_s: number;
  f_start_hz: number;
  f_stop_hz: number;
  points_per_decade: number;
  sweep_component_id?: string | null;
  sweep_param: string;
  sweep_start: number;
  sweep_stop: number;
  sweep_steps: number;
  probe_node?: string | null;
  probe_out_node?: string | null;
  ambient_temp_c: number;
  load_torque_nm: number;
  clock_cycles: number;
  include_advanced_analysis: boolean;
}

export interface EEECircuitDefinition {
  domain_mode: EEEDomainMode;
  components: EEEComponentSpec[];
  wires: EEEWireSpec[];
  sim_settings: EEESimulationSettings;
}

export interface EEEValidationIssue {
  severity: "error" | "warning" | "info";
  code: string;
  component_id?: string | null;
  message: string;
  suggestion: string;
}

export interface EEEValidationResponse {
  is_valid: boolean;
  issues: EEEValidationIssue[];
  floating_nodes: string[];
  short_circuits: string[];
  missing_ground: boolean;
  node_count: number;
  net_map: Record<string, string>;
  pin_node_map: Record<string, string>;
  spice_netlist: string;
  ngspice_available: boolean;
}

export interface EEEComponentTelemetry {
  component_id: string;
  type: string;
  label: string;
  voltage_drop_v: number;
  current_a: number;
  conventional_current_dir: string;
  electron_flow_dir: string;
  power_w: number;
  operating_region: string;
  overloaded: boolean;
  limit_warning?: string | null;
  support_level: string;
  extra: Record<string, unknown>;
}

export interface EEEDcOpResult {
  converged: boolean;
  iterations: number;
  node_voltages: Record<string, number>;
  components: EEEComponentTelemetry[];
  total_power_supplied_w: number;
  total_power_dissipated_w: number;
}

export interface EEEDcSweepResult {
  component_id: string;
  param: string;
  sweep_values: number[];
  node_traces: Record<string, number[]>;
  current_traces: Record<string, number[]>;
}

export interface EEEAcSweepResult {
  input_node: string;
  output_node: string;
  frequencies_hz: number[];
  gain_db: number[];
  phase_deg: number[];
  input_impedance_ohm: number[];
  cutoff_3db_hz?: number | null;
  resonance_hz?: number | null;
  max_gain_db: number;
}

export interface EEETransientResult {
  time_s: number[];
  node_voltages: Record<string, number[]>;
  component_currents: Record<string, number[]>;
  component_powers: Record<string, number[]>;
  method: string;
}

export interface EEEOscilloscopeStats {
  trace_name: string;
  v_pp: number;
  v_rms: number;
  v_avg: number;
  v_min: number;
  v_max: number;
  frequency_hz: number;
  period_s: number;
  thd_pct: number;
}

export interface EEEInstrumentReadout {
  instrument_id: string;
  instrument_type: string;
  label: string;
  mode: string;
  primary_value: string;
  unit: string;
  metrics: Record<string, unknown>;
  oscilloscope_stats: EEEOscilloscopeStats[];
}

export interface EEETopologyDetection {
  detected_type: string;
  confidence: string;
  summary: string;
  equations: string[];
  theoretical_metrics: Record<string, unknown>;
  simulated_comparison: Record<string, unknown>;
}

export interface EEEAdvancedAnalysis {
  thd_pct?: number | null;
  fft_frequencies_hz: number[];
  fft_magnitudes_v: number[];
  estimated_thermal_noise_uv_rms?: number | null;
  efficiency_pct?: number | null;
  power_factor?: number | null;
  sensitivities: Array<{
    component: string;
    parameter: string;
    normalized_sensitivity: number;
  }>;
  transfer_summary?: string | null;
}

export interface EEESimulationResponse {
  validation: EEEValidationResponse;
  spice_netlist: string;
  dc_op?: EEEDcOpResult | null;
  dc_sweep?: EEEDcSweepResult | null;
  ac_sweep?: EEEAcSweepResult | null;
  transient?: EEETransientResult | null;
  power_electronics?: Record<string, unknown> | null;
  machine_analysis?: Record<string, unknown> | null;
  digital_sequential?: Record<string, unknown> | null;
  instruments: EEEInstrumentReadout[];
  auto_topology: EEETopologyDetection[];
  advanced_analysis?: EEEAdvancedAnalysis | null;
  safety_disclaimer: string;
  execution_time_ms: number;
}

export interface EEEProjectResponse {
  id: string;
  owner_id: string;
  name: string;
  description: string;
  created_at: string;
  updated_at: string;
}

export interface EEECircuitResponse {
  id: string;
  owner_id: string;
  project_id?: string | null;
  folder_name: string;
  name: string;
  description: string;
  domain_mode: string;
  component_count: number;
  wire_count: number;
  is_shared: boolean;
  share_token: string;
  circuit_json: EEECircuitDefinition;
  last_summary_json: Record<string, unknown>;
  created_at: string;
  updated_at: string;
}

export interface EEECurriculumExperiment {
  id: string;
  subject: string;
  difficulty: "Beginner" | "Intermediate" | "Advanced";
  title: string;
  objective: string;
  required_components: string[];
  theory: string;
  formulas: string[];
  instructions: string[];
  expected_results: string;
  circuit_json: EEECircuitDefinition;
}
