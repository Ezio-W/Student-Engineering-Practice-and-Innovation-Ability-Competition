export type DeviceStatus = "normal" | "warning" | "attack" | "isolated" | "down";
export type PortStatus = "up" | "down" | "isolated" | "warning";
export type LinkState = "normal" | "warning" | "attack" | "diverted" | "scan" | "down";
export type ScenarioType = "normal" | "ddos" | "east_west_scan" | "spine_failure";
export type ViewMode = "physical" | "xray" | "thermal";
export type EngineMode = "sim" | "mininet";

// --- Raw wire types from digital-twin/backend (dcn-twin/1.0) ---
export interface WireNode {
  id: string;
  kind: "host" | "leaf" | "spine" | "scrubber" | "border";
  rack: string;
  u: number;
  ip: string | null;
  port: string | null;
  status: "normal" | "attacked" | "congested" | "isolated" | "down";
  rx_gbps: number;
  tx_gbps: number;
  drop_pct: number;
  rtt_ms: number;
}

export interface WireRack {
  id: string;
  role: string;
  leaf: string | null;
  hosts: string[];
  power_kw: number;
  temp_in_c: number;
  temp_out_c: number;
  pue: number;
}

export interface WireLink {
  id: string;
  a: string;
  b: string;
  capacity_gbps: number;
  util_pct: number;
  state: "up" | "high" | "congested" | "cleaning" | "down";
  note: string;
}

export interface WireFlow {
  table: number;
  priority: number;
  cookie: string;
  match: Record<string, unknown>;
  actions: Record<string, unknown>[];
  packet_count: number;
  byte_count: number;
  duration_s: number;
  purpose: string;
}

export interface WireAlert {
  id: string;
  severity: "info" | "warning" | "critical";
  code: string;
  message: string;
  scope: {
    rack: string | null;
    u: number | null;
    node: string | null;
    port: string | null;
    link: string | null;
  };
  ts: number;
  cleared: boolean;
}

export interface ShapingLimits {
  border_policer_drop_pps?: number | null;
  scrub_rx_mbps?: number | null;
  border_offered_mbps?: number | null;
  h3_egress_cap_mbps?: number | null;
  h3_nominal_cap_mbps?: number | null;
  border_ingress_cap_mbps?: number | null;
}

export interface StageFrame {
  rev: number;
  index: number;
  title: string;
  detail: string;
  focus: string | null;
  ms: number | null;
  total_ms: number;
  timing_basis?: "command" | "local" | "forecast" | "observation" | "ovs" | null;
  source?: "sim" | "vm" | "vm-live" | "vm-recorded";
  step_count?: number;
  recorded_labels?: string[];
  recorded_run?: string;
  recorded_network?: ShapingLimits & {loss_pct?: number; loss_window_rounds?: number; rtt_ms?: number; throughput_mbps?: number; business_udp_goodput_mbps?: number; flow_count?: number};
  vm_evidence?: Record<string, unknown>;
  vm_network?:
    | { status: "offline" | "unavailable" }
    | { status: "measured"; received_at: string; scenario: string; flow_count: number; probe_path?: string;
        sample_age_ms: number | null; loss_pct: number | null; rtt_ms: number | null; forward_mbps?: number | null };
  passed?: boolean;
}

export interface BusinessLoad {
  profile: "daily" | "peak" | "capacity";
  status: "idle" | "running" | "done" | "no_pass" | "timeout" | "interrupted" | "unavailable";
  progress?: number | null;
  total_rounds?: number | null;
  baseline_mbps?: number | null;
  peak_available?: boolean;
  after_mbps?: number | null;
  offered_mbps?: number | null;
  received_mbps?: number | null;
}

export interface WireStateData {
  stage?: StageFrame;
  b3_airflow_scale?: number | null;
  engine: string;
  tick: number;
  uptime_s: number;
  fabric: ShapingLimits & {
    throughput_gbps: number;
    avg_rtt_ms: number;
    loss_pct: number;
    business_udp_goodput_mbps?: number | null;
    business_load?: BusinessLoad | null;
    business_udp_loss_pct?: number | null;
    model_upstream_cap_gbps?: number | null;
    model_scrub_gbps?: number | null;
    flows_active: number;
    links_down: number;
    clients: number;
  };
  policies: {
    meter_rate_gbps: number | null;
    scrub: boolean;
    hybrid_guard?: boolean;
    isolate: boolean;
    reroute: boolean;
    auto_pilot?: boolean;
    predictive_mode?: boolean;
    online_calibration?: boolean;
    thermal_threshold_c?: number;
    auto_decision_reason?: string;
    last_failover_ms?: number | null;
  };
  attack: {
    active: boolean;
    intensity_gbps: number;
    target_host: string | null;
    target_rack: string | null;
    port: string | null;
  };
  scan: {
    active: boolean;
    src_host: string | null;
    src_rack: string | null;
    src_u: number | null;
    dst_hosts: string[];
  };
  racks: WireRack[];
  nodes: WireNode[];
  links: WireLink[];
  alerts: WireAlert[];
  forecast?: TwinForecast | null;
  calibration?: TwinCalibration | null;
  decision_snapshot?: DecisionSnapshot | null;
}

export interface TwinCalibration {
  enabled: boolean;
  a2_g_th_est: number;
  b3_g_th_est: number;
  a2_drift_pct: number;
  b3_drift_pct: number;
  rmse_c: number;
}

export interface PolicyForecast {
  strategy: string;
  pred_loss_pct: number;
  pred_a2_peak_c: number;
  pred_a2_steady_c: number;
  pred_b3_steady_c: number;
  pred_pue: number;
  breaches_redline: boolean;
  t_s?: number[];
  a2_trace_c?: number[];
  b3_trace_c?: number[];
}

export interface TwinForecast {
  horizon_s: number;
  compute_ms: number;
  recommended: string;
  pingpong_risk?: boolean;
  active_attack?: boolean;
  threshold_c?: number;
  meter: PolicyForecast | null;
  scrub: PolicyForecast | null;
  hybrid?: PolicyForecast | null;
}

export interface DecisionSnapshot {
  ts: number;
  attack_gbps: number;
  target_rack: string;
  a2_temp_c: number;
  recommended: string;
  compute_ms: number;
  meter: PolicyForecast | null;
  scrub: PolicyForecast | null;
  hybrid: PolicyForecast | null;
}

// --- Normalized View-Model Types for 3D Twin & Pad UI ---
export interface PortInfo {
  id: string;
  name: string;
  status: PortStatus;
  rx_gbps: number;
  tx_gbps: number;
  drop_pct: number;
  connected_to: string;
}

export interface DeviceUnit {
  id: string;
  name: string;
  role: "leaf" | "spine" | "host" | "scrubber" | "border";
  u_start: number;
  u_height: number;
  ip: string;
  status: DeviceStatus;
  rx_gbps: number;
  drop_pct: number;
  ports: PortInfo[];
}

export interface RackInfo {
  id: string; // e.g. "Rack-A1"
  shortId: string; // e.g. "A1"
  label: string;
  row: "A" | "B";
  col: number;
  role: string;
  status: DeviceStatus;
  badgeKey: string;
  power_kw: number;
  temp_in_c: number;
  temp_out_c: number;
  pue: number;
  devices: DeviceUnit[];
}

export interface LinkInfo {
  id: string;
  source_rack: string;
  target_rack: string;
  source_node: string;
  target_node: string;
  utilization_pct: number;
  state: LinkState;
  kind: "spine_leaf" | "edge" | "scrubber" | "east_west";
}

export interface FlowRule {
  switch_id: string;
  table_id: number;
  priority: number;
  cookie: string;
  match: string;
  actions: string;
  packet_count: number;
  byte_count: number;
  duration_s: number;
  status: "base" | "mitigation" | "miss";
  note: string;
}

export interface TelemetryPoint extends ShapingLimits {
  business_load?: BusinessLoad | null;
  model_scrub_gbps?: number | null;
  model_upstream_cap_gbps?: number | null;
  timestamp: string;
  throughput_gbps: number;
  latency_ms: number;
  packet_loss_pct: number;
  business_udp_goodput_mbps?: number | null;
  business_udp_loss_pct?: number | null;
  active_rules: number;
  pue: number;
}

export interface ComparisonMetrics {
  scenario_label_zh: string;
  scenario_label_en: string;
  traditional_mttr_s: number;
  sdn_mttr_s: number;
  traditional_loss_pct: number;
  sdn_loss_pct: number;
  traditional_latency_ms: number;
  sdn_latency_ms: number;
  same_rack_impact_pct: number;
  mitigated: boolean;
}

export interface EventLog {
  id: string;
  timestamp: string;
  level: "info" | "warning" | "critical" | "success";
  message: string;
}

export interface PolicyState {
  attack_rate_gbps: number;
  meter_rate_gbps: number | null;
  divert_scrubber: boolean;
  hybrid_guard?: boolean;
  micro_segmentation: boolean;
  dynamic_reroute: boolean;
  auto_pilot: boolean;
  predictive_mode?: boolean;
  online_calibration?: boolean;
  thermal_threshold_c: number;
  auto_decision_reason: string;
  last_failover_ms?: number | null;
}

export interface LiveComputationStats {
  tick: number;
  uptime_s: number;
  live_pps: number;
  a2_rx_gbps: number;
  a2_power_kw: number;
  a2_temp_out_c: number;
  b3_temp_out_c: number;
  peak_loss_pct: number;
  peak_latency_ms: number;
  peak_temp_c: number;
  actual_mttr_s: number;
  step_stage: 0 | 1 | 2 | 3 | 4;
}

export interface SystemSnapshot {
  stage?: StageFrame;
  b3_airflow_scale?: number | null;
  engine_mode: EngineMode;
  active_scenario: ScenarioType;
  view_mode: ViewMode;
  focused_rack: string | null;
  policies: PolicyState;
  racks: RackInfo[];
  links: LinkInfo[];
  flow_rules: FlowRule[];
  telemetry_history: TelemetryPoint[];
  current_metrics: TelemetryPoint;
  live_calc: LiveComputationStats;
  comparison: ComparisonMetrics;
  event_logs: EventLog[];
  lan_pad_url: string;
  forecast?: TwinForecast | null;
  calibration?: TwinCalibration | null;
  decision_snapshot?: DecisionSnapshot | null;
}

export type CommandAction =
  | "inject_scenario"
  | "set_attack_rate"
  | "set_meter_limit"
  | "toggle_scrubber"
  | "toggle_micro_segmentation"
  | "toggle_dynamic_reroute"
  | "set_view_mode"
  | "focus_rack"
  | "set_engine"
  | "set_auto_pilot"
  | "set_predictive_mode"
  | "set_rack_cooling"
  | "reset";
