from __future__ import annotations

from typing import Any, Literal
from pydantic import BaseModel, Field


class PortInfo(BaseModel):
    id: str
    name: str
    status: Literal["up", "down", "isolated", "warning"] = "up"
    rx_mbps: float = 0.0
    tx_mbps: float = 0.0
    dropped_pkts: int = 0
    connected_to: str = ""


class DeviceUnit(BaseModel):
    id: str
    name: str
    role: Literal["leaf", "spine", "host", "scrubber", "edge"]
    u_start: int
    u_height: int
    ip: str = ""
    status: Literal["normal", "warning", "attack", "isolated", "down"] = "normal"
    cpu_pct: float = 12.0
    ports: list[PortInfo] = Field(default_factory=list)


class RackInfo(BaseModel):
    id: str
    label: str
    row: Literal["A", "B"]
    col: int
    role: str
    status: Literal["normal", "warning", "attack", "isolated", "down"] = "normal"
    badge: str = ""
    power_kw: float = 4.2
    temp_c: float = 23.5
    devices: list[DeviceUnit] = Field(default_factory=list)


class LinkInfo(BaseModel):
    id: str
    source_rack: str
    target_rack: str
    source_node: str
    target_node: str
    bandwidth_mbps: float = 10000.0
    utilization_pct: float = 12.0
    state: Literal["normal", "warning", "attack", "diverted", "scan", "down"] = "normal"
    kind: Literal["spine_leaf", "edge", "scrubber", "east_west"] = "spine_leaf"


class FlowRule(BaseModel):
    switch_id: str
    table_id: int = 0
    priority: int = 10
    match: str
    actions: str
    packet_count: int = 0
    byte_count: int = 0
    status: Literal["active", "mitigation"] = "active"
    note: str = ""


class TelemetryPoint(BaseModel):
    timestamp: str
    throughput_mbps: float
    latency_ms: float
    packet_loss_pct: float
    active_rules: int
    pue: float


class ComparisonMetrics(BaseModel):
    scenario_label: str = "Normal Baseline"
    traditional_mttr_s: float = 900.0
    sdn_mttr_s: float = 4.2
    traditional_loss_pct: float = 41.8
    sdn_loss_pct: float = 0.3
    traditional_latency_ms: float = 82.0
    sdn_latency_ms: float = 2.6
    same_rack_impact_pct: float = 0.0
    mitigated: bool = False


class EventLog(BaseModel):
    id: int
    timestamp: str
    level: Literal["info", "warning", "critical", "success"] = "info"
    message: str


class PolicyState(BaseModel):
    attack_rate_gbps: float = 40.0
    meter_limit_mbps: float = 1000.0
    divert_scrubber: bool = False
    micro_segmentation: bool = False
    dynamic_reroute: bool = False


class SystemSnapshot(BaseModel):
    engine_mode: Literal["simulator", "mininet"] = "simulator"
    mininet_connected: bool = False
    mininet_url: str = "http://192.168.56.101:8080"
    active_scenario: Literal["normal", "ddos", "east_west_scan", "spine_failure"] = "normal"
    view_mode: Literal["physical", "xray"] = "physical"
    focused_rack: str | None = None
    policies: PolicyState = Field(default_factory=PolicyState)
    racks: list[RackInfo] = Field(default_factory=list)
    links: list[LinkInfo] = Field(default_factory=list)
    flow_rules: list[FlowRule] = Field(default_factory=list)
    telemetry_history: list[TelemetryPoint] = Field(default_factory=list)
    current_metrics: TelemetryPoint
    comparison: ComparisonMetrics = Field(default_factory=ComparisonMetrics)
    event_logs: list[EventLog] = Field(default_factory=list)
    lan_urls: dict[str, str] = Field(default_factory=dict)


class CommandRequest(BaseModel):
    action: Literal[
        "inject_scenario",
        "set_attack_rate",
        "set_meter_limit",
        "toggle_scrubber",
        "toggle_micro_segmentation",
        "toggle_dynamic_reroute",
        "set_view_mode",
        "focus_rack",
        "reset",
    ]
    value: Any = None


class EngineSwitchRequest(BaseModel):
    mode: Literal["simulator", "mininet"]
    controller_url: str | None = None
