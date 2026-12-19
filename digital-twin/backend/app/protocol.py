"""Wire protocol for the DC digital-twin gateway (dcn-twin/1.0).

Single source of truth shared by the FastAPI gateway, the pure-Python simulator,
and (Day 6) the Mininet engine adapter. Anything on the wire is defined here.

Conventions
-----------
* snake_case everywhere, unit suffix on every numeric field:
  _gbps (Gbit/s), _ms (millisecond), _pct (0-100), _kw, _c (Celsius), _s (second).
* Envelope: {"v":1,"type":<str>,"ts":<unix ms float>,"seq":<int>,"data":{...}}
* Times are unix epoch milliseconds (server clock).
* Every server->client message is broadcast to all clients; commands are
  client->server only and are answered 1:1 with an `ack` or `error`.
"""
from __future__ import annotations

import time
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, Field

PROTOCOL = "dcn-twin/1.0"
PROTOCOL_VERSION = 1


# --------------------------------------------------------------------------- #
# enums
# --------------------------------------------------------------------------- #
class NodeKind(str, Enum):
    host = "host"
    leaf = "leaf"
    spine = "spine"
    scrubber = "scrubber"
    border = "border"


class NodeStatus(str, Enum):
    normal = "normal"
    attacked = "attacked"
    congested = "congested"
    isolated = "isolated"
    down = "down"


class LinkState(str, Enum):
    up = "up"
    high = "high"          # 高负载
    congested = "congested"
    cleaning = "cleaning"  # 清洗牵引
    down = "down"


class Severity(str, Enum):
    info = "info"
    warning = "warning"
    critical = "critical"


class Action(str, Enum):
    inject_ddos = "inject_ddos"
    inject_scan = "inject_scan"
    inject_link_failure = "inject_link_failure"
    set_meter_rate = "set_meter_rate"
    mitigate_scrub = "mitigate_scrub"
    micro_isolate = "micro_isolate"
    enable_reroute = "enable_reroute"
    set_auto_pilot = "set_auto_pilot"
    set_rack_cooling = "set_rack_cooling"
    set_business_profile = "set_business_profile"
    set_engine = "set_engine"
    reset = "reset"


# --------------------------------------------------------------------------- #
# client -> server
# --------------------------------------------------------------------------- #
class Command(BaseModel):
    """One operator action. `params` is validated per-action by the engine."""

    action: Action
    params: dict[str, Any] = Field(default_factory=dict)


class CommandEnvelope(BaseModel):
    type: Literal["command"] = "command"
    v: int = PROTOCOL_VERSION
    ts: float = Field(default_factory=lambda: time.time() * 1000.0)
    seq: int = 0
    data: Command


# --------------------------------------------------------------------------- #
# server -> client
# --------------------------------------------------------------------------- #
class Link(BaseModel):
    id: str
    a: str
    b: str
    capacity_gbps: float
    util_pct: float
    state: LinkState
    note: str = ""


class Node(BaseModel):
    id: str
    kind: NodeKind
    rack: str
    u: int
    ip: str | None = None
    port: str | None = None  # switch port that owns this node, e.g. s2-eth3
    status: NodeStatus = NodeStatus.normal
    rx_gbps: float = 0.0
    tx_gbps: float = 0.0
    drop_pct: float = 0.0
    rtt_ms: float = 0.0


class Rack(BaseModel):
    id: str
    role: str
    leaf: str | None = None
    hosts: list[str] = Field(default_factory=list)
    power_kw: float = 0.0
    temp_in_c: float = 0.0
    temp_out_c: float = 0.0
    pue: float = 0.0


class BusinessLoad(BaseModel):
    profile: Literal["daily", "peak", "capacity"]
    status: Literal["idle", "running", "done", "no_pass", "timeout", "interrupted", "unavailable"]
    progress: int | None = None
    total_rounds: int | None = None
    baseline_mbps: float | None = None
    peak_available: bool = False
    after_mbps: float | None = None
    offered_mbps: float | None = None
    received_mbps: float | None = None


class Fabric(BaseModel):
    throughput_gbps: float = 0.0
    avg_rtt_ms: float = 0.0
    loss_pct: float = 0.0
    business_udp_goodput_mbps: float | None = None
    business_udp_loss_pct: float | None = None
    business_load: BusinessLoad | None = None
    h3_egress_cap_mbps: float | None = None
    h3_nominal_cap_mbps: float | None = None
    border_ingress_cap_mbps: float | None = None
    border_offered_mbps: float | None = None
    border_policer_drop_pps: float | None = None
    scrub_rx_mbps: float | None = None
    model_scrub_gbps: float | None = None
    model_upstream_cap_gbps: float | None = None
    flows_active: int = 0
    links_down: int = 0
    clients: int = 0


class Policies(BaseModel):
    meter_rate_gbps: float | None = None
    scrub: bool = False
    hybrid_guard: bool = False
    isolate: bool = False
    reroute: bool = False
    auto_pilot: bool = False
    predictive_mode: bool = True
    online_calibration: bool = True
    thermal_threshold_c: float = 33.8
    auto_decision_reason: str = ""
    last_failover_ms: float | None = None


class TwinCalibration(BaseModel):
    enabled: bool = True
    a2_g_th_est: float = 0.1471
    b3_g_th_est: float = 0.1471
    a2_drift_pct: float = 0.0
    b3_drift_pct: float = 0.0
    rmse_c: float = 0.0


class PolicyForecast(BaseModel):
    strategy: str
    pred_loss_pct: float
    pred_a2_peak_c: float
    pred_a2_steady_c: float
    pred_b3_steady_c: float
    pred_pue: float
    breaches_redline: bool
    t_s: list[float] = Field(default_factory=list)
    a2_trace_c: list[float] = Field(default_factory=list)
    b3_trace_c: list[float] = Field(default_factory=list)


class TwinForecast(BaseModel):
    horizon_s: float = 30.0
    compute_ms: float = 0.0
    recommended: str = "none"
    pingpong_risk: bool = False
    active_attack: bool = False
    threshold_c: float = 33.8
    meter: PolicyForecast | None = None
    scrub: PolicyForecast | None = None
    hybrid: PolicyForecast | None = None


class DecisionSnapshot(BaseModel):
    """Frozen snapshot of the Twin lookahead decision taken for the current attack."""
    ts: float = 0.0
    attack_gbps: float = 0.0
    target_rack: str = "A2"
    a2_temp_c: float = 0.0
    recommended: str = "meter"
    compute_ms: float = 0.0
    meter: PolicyForecast | None = None
    scrub: PolicyForecast | None = None
    hybrid: PolicyForecast | None = None


class Attack(BaseModel):
    active: bool = False
    intensity_gbps: float = 0.0
    target_host: str | None = None
    target_rack: str | None = None
    port: str | None = None


class Scan(BaseModel):
    active: bool = False
    src_host: str | None = None
    src_rack: str | None = None
    src_u: int | None = None
    dst_hosts: list[str] = Field(default_factory=list)


class Flow(BaseModel):
    table: int = 0
    priority: int
    cookie: str
    match: dict[str, Any]
    actions: list[dict[str, Any]]
    packet_count: int = 0
    byte_count: int = 0
    duration_s: float = 0.0
    purpose: str = ""


class Scope(BaseModel):
    rack: str | None = None
    u: int | None = None
    node: str | None = None
    port: str | None = None
    link: str | None = None


class Alert(BaseModel):
    id: str
    severity: Severity
    code: str
    message: str
    scope: Scope
    ts: float = Field(default_factory=lambda: time.time() * 1000.0)
    cleared: bool = False


class StateData(BaseModel):
    engine: str
    b3_airflow_scale: float | None = None
    tick: int
    uptime_s: float
    fabric: Fabric
    policies: Policies
    attack: Attack
    scan: Scan
    racks: list[Rack]
    nodes: list[Node]
    links: list[Link]
    # 当前仍处于激活状态的告警全量列表。
    # `alert` 帧只负责"变化事件"，晚加入的客户端（例如演示中途连上的 iPad）
    # 靠这里的快照补齐，避免漏掉已经存在的告警。
    alerts: list["Alert"] = Field(default_factory=list)
    forecast: TwinForecast | None = None
    calibration: TwinCalibration | None = None
    decision_snapshot: DecisionSnapshot | None = None


class HelloData(BaseModel):
    protocol: str = PROTOCOL
    version: int = PROTOCOL_VERSION
    engine: str
    engines_available: list[str]
    tick_hz: float
    server_time_ms: float
    topology: dict[str, Any]
    root_model: str = "2 Spine + 4 Leaf + 8 Host + 1 Scrubber + 1 Border"


class AckData(BaseModel):
    ok: bool = True
    action: str
    message: str = ""
    detail: dict[str, Any] = Field(default_factory=dict)


class ErrorData(BaseModel):
    ok: bool = False
    action: str = ""
    code: str = "bad_request"
    message: str = ""


def envelope(kind: str, data: BaseModel | dict[str, Any], seq: int = 0,
             ts: float | None = None) -> dict[str, Any]:
    """Build the wire envelope. `data` is dumped with alias-free field names."""
    payload = data.model_dump(mode="json") if isinstance(data, BaseModel) else data
    return {
        "v": PROTOCOL_VERSION,
        "type": kind,
        "ts": time.time() * 1000.0 if ts is None else ts,
        "seq": seq,
        "data": payload,
    }
