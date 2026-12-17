# dcn-twin/1.0 协议说明书（Day 1 冻结版）

> 本文件是**唯一权威**。前端（Day 2–4）、iPad 端（Day 4）、Mininet 引擎（Day 5–6）全部以此为契约；
> 任何字段改动必须同时改 `backend/app/protocol.py`（Pydantic 模型）与本文档，不允许只改一边。

- 传输：WebSocket，路径 `/ws`，文本帧，UTF-8 JSON。
- 推送频率：`state` / `flows` 10 Hz（`tick_hz=10`）；`alert` 事件驱动、立即推送。
- 指令通道：同一 socket 上行 `command`，下行 1:1 回复 `ack` 或 `error`。
- REST 影子接口（调试用）：`GET /api/health`、`GET /api/state`、`GET /api/flows`、`POST /api/command`。

## 1. 信封

所有报文（含指令）统一信封：

```json
{ "v": 1, "type": "state", "ts": 1700000000123.0, "seq": 42, "data": { } }
```

| 字段 | 类型 | 说明 |
|---|---|---|
| `v` | int | 协议版本，当前固定 `1` |
| `type` | string | `hello` `state` `flows` `alert` `ack` `error` `command` |
| `ts` | float | 服务端 unix 毫秒时间戳；`ack`/`error` 回显指令的 `ts` |
| `seq` | int | 服务端单调递增（便于丢帧排查）；客户端指令自带 `seq` |
| `data` | object | 见下 |

**约定**：字段名 `snake_case`；数值字段一律带单位后缀
`_gbps`（Gbit/s）、`_ms`（毫秒）、`_pct`（0–100）、`_kw`、`_c`（℃）、`_s`（秒）、`_pps`（包/秒）。
前端不得自行换算单位，只做显示格式化。

## 2. 服务端 → 客户端

### 2.1 `hello`（连接建立即发一次）

```json
{
  "protocol": "dcn-twin/1.0",
  "version": 1,
  "engine": "sim",
  "engines_available": ["sim", "mininet"],
  "tick_hz": 10.0,
  "server_time_ms": 1700000000123.0,
  "root_model": "2 Spine + 4 Leaf + 8 Host + 1 Scrubber + 1 Border",
  "topology": {
    "capacity_gbps": 10.0,
    "racks": [{ "id": "A2", "role": "access", "u_total": 42, "leaf": "leaf2", "hosts": ["host3", "host4"] }],
    "nodes": [{ "id": "host3", "kind": "host", "rack": "A2", "u": 18, "ip": "10.0.2.3", "port": "s2-eth3" }],
    "links": [{ "id": "leaf2-spine1", "a": "leaf2", "b": "spine1", "kind": "fabric", "capacity_gbps": 10.0 }]
  }
}
```

`topology` 是**静态**资产表，前端只在 `hello` 里读一次并缓存：机柜、U 位、IP、端口、链路拓扑全部由它驱动。
`state` 只携带动态数值，避免 5 Hz 重传静态数据。

节点清单固定 16 个：`spine1/2`、`leaf1..4`、`host1..8`、`scrubber`、`border`。

| 编号 | 机柜 | U 位 | IP | 端口 |
|---|---|---|---|---|
| host1 | A1 | 18 | 10.0.1.1 | s1-eth1 |
| host2 | A1 | 30 | 10.0.1.2 | s1-eth2 |
| host3 | **A2** | **18** | **10.0.2.3** | **s2-eth3** |
| host4 | A2 | 30 | 10.0.2.4 | s2-eth4 |
| host5..8 | A3/A4 | 18/30 | 10.0.3.5 … 10.0.4.8 | s3-eth5 … s4-eth8 |

（三号机柜的 B1/B2 = Spine，B3 = 清洗机柜 Scrubber，B4 = 边界网关。42U 机柜，交换机在 U42。）

### 2.2 `state`（5 Hz 全量快照）

```json
{
  "engine": "sim",
  "tick": 812,
  "uptime_s": 162.4,
  "fabric": { "throughput_gbps": 4.42, "avg_rtt_ms": 2.17, "loss_pct": 25.0,
              "flows_active": 3, "links_down": 0, "clients": 1 },
  "policies": { "meter_rate_gbps": 2.0, "scrub": false, "isolate": false, "reroute": false },
  "attack": { "active": true, "intensity_gbps": 8.0, "target_host": "host3",
              "target_rack": "A2", "port": "s2-eth3" },
  "scan":   { "active": false, "src_host": null, "src_rack": null, "src_u": null, "dst_hosts": [] },
  "racks":  [ { "id": "A2", "role": "access", "leaf": "leaf2", "hosts": ["host3","host4"],
                "power_kw": 1.94, "temp_in_c": 24.3, "temp_out_c": 34.1, "pue": 1.41 } ],
  "nodes":  [ { "id": "host3", "kind": "host", "rack": "A2", "u": 18, "ip": "10.0.2.3",
                "port": "s2-eth3", "status": "attacked",
                "rx_gbps": 2.05, "tx_gbps": 1.48, "drop_pct": 25.0, "rtt_ms": 2.9 } ],
  "links":  [ { "id": "leaf2-spine1", "a": "leaf2", "b": "spine1", "capacity_gbps": 10.0,
                "util_pct": 20.5, "state": "up", "note": "" } ],
  "alerts": [ { "id": "DDoS_FLOOD-3", "severity": "critical", "code": "DDoS_FLOOD",
                "message": "…", "scope": { "rack": "A2", "u": 18, "port": "s2-eth3" },
                "ts": 1700000000123.0, "cleared": false } ]
}
```

> `alerts` 是**当前仍激活的告警全量快照**。`alert` 帧只负责"变化事件"，晚加入的客户端
> （例如演示进行到一半才连上的 iPad）必须靠这里的快照补齐，否则会漏掉已经存在的告警。
> 前端做法：`state.alerts` 里消失的 id 视为已恢复。

**状态枚举**

| 字段 | 取值 | 前端语义 |
|---|---|---|
| `node.status` | `normal` `attacked` `congested` `isolated` `down` | 正常 / 正被攻击 / 拥塞 / 已微隔离 / 宕 |
| `link.state` | `up` `high` `congested` `cleaning` `down` | 绿 / 黄(≥60%) / 红(≥85%) / 紫(清洗牵引) / 灰(断) |

### 2.3 `flows`（5 Hz，OpenFlow 1.3 table 0）

```json
{ "flows": [ { "table": 0, "priority": 300, "cookie": "0x3e9",
               "match": { "eth_type": 2054, "ipv4_dst": "10.0.2.3" },
               "actions": [ { "set_field": { "tunnel_id": 100 } },
                            { "output": "spine1-scrubber" } ],
               "packet_count": 631400, "byte_count": 404096000,
               "duration_s": 8.2, "purpose": "DDoS 牵引至 Rack-B3 清洗机柜" } ] }
```

字段名对齐真实 OvS `ovs-ofctl dump-flows`，Day 6 可直接映射真引擎输出：

- `match`：`in_port` / `eth_type`（十进制，`0x0800`=2048，`0x86dd`=34525）/ `ip_proto` / `ipv4_dst` / `ipv4_src` / `tcp_dst`。
- `actions`：`output`（端口名）| `drop` | `meter_id`+`rate_gbps` | `group` | `set_field`。
- `purpose` 是给人看的中文说明，答辩时可直接投屏。

### 2.4 `alert`（事件驱动，含清除帧）

```json
{ "id": "DDoS_FLOOD-3", "severity": "critical", "code": "DDoS_FLOOD",
  "message": "DDoS 洪泛进入 host3，8.0 Gbps，业务丢包 82.5%",
  "scope": { "rack": "A2", "u": 18, "node": "host3", "port": "s2-eth3" },
  "ts": 1700000000123.0, "cleared": false }
```

| `code` | severity | 触发条件 |
|---|---|---|
| `DDoS_FLOOD` | critical | 攻击生效且未被清洗/限速抑制 |
| `LATERAL_SCAN` | warning | 内网横向探测且未微隔离 |
| `LINK_DOWN` | critical | spine1 链路中断 |
| `THERMAL_WARN` | warning | 某机柜 PUE > 1.62（网络过载→热负荷） |

**同一 `code` 同一时刻只有一条活动告警**：状态变化时更新 `message`；恢复时补发 `cleared: true` 的同一 `id`，
前端据此把告警置灰划掉，不要自己维护定时清除。`scope` 就是"物理位置定位"的载荷，Day 3 的 3D 高亮直接吃它。

### 2.5 `ack` / `error`

```json
{ "ok": true,  "action": "inject_ddos", "message": "inject_ddos applied",
  "detail": { "target_host": "host3", "target_rack": "A2", "port": "s2-eth3", "intensity_gbps": 8.0 } }

{ "ok": false, "action": "set_engine", "code": "engine_unavailable",
  "message": "mininet 引擎在 Day 6 接入，本版本仅 sim 可用（协议已预留）" }
```

错误码：`bad_envelope`（JSON 不合协议）、`bad_param`（参数越界）、`unknown_action`、
`engine_unavailable`（引擎未接入）。前端收到 `error` 一律弹提示，**不要静默**。

## 3. 客户端 → 服务端：`command`

```json
{ "type": "command", "v": 1, "ts": 1700000000000, "seq": 7,
  "data": { "action": "inject_ddos", "params": { "target_rack": "A2", "intensity_gbps": 8.0 } } }
```

| `action` | `params` | 约束 | 效果 |
|---|---|---|---|
| `inject_ddos` | `target_rack`(默认A2), `intensity_gbps`(0.1–100) | P0 场景一 | 锁定 `host3`，`port=s2-eth3` |
| `inject_scan` | `src_host`(默认host3) | P0 场景二 | 向其余 7 台 host 发起 48 kpps 探测 |
| `inject_link_failure` | `link`(`spine1` 或具体链路 id) | P1 场景三 | 断开 6 条 spine1 相关链路 |
| `set_meter_rate` | `rate_gbps`(0.1–10) 或 `null` | 限速 | 下发 meter 流表；`null` 撤销 |
| `mitigate_scrub` | `enabled`(bool) | 一键清洗 | 牵引至 Rack-B3，残差 3% |
| `micro_isolate` | `enabled`(bool) | 一键微隔离 | 在 `s2-eth3` 下发 DROP |
| `enable_reroute` | `enabled`(bool) | 动态重路由 | ECMP 切至 spine2 |
| `set_auto_pilot` | `enabled`(bool), `predictive_mode`(bool), `online_calibration`(bool), `thermal_threshold_c`(float) | 自动闭环 | 启停快慢双闭环、30s 前瞻推演与在线热导自校准 |
| `set_rack_cooling` | `rack`(`A1..B4`), `airflow_scale`(0.5–1.3) | 热失配/降额 | 模拟机柜风道衰减/冷却降额（如 `B3=0.75` 验证防热乒乓） |
| `set_engine` | `engine`: `sim` \| `mininet` | 双引擎切换 | `sim` Python 仿真 ↔ Ubuntu VM `mininet` 热切换 |
| `reset` | — | 复位 | 清空攻击/扫描/策略/告警并恢复标称风量 |

指令是**幂等可重放**的：重复下发同一条只刷新状态，不叠加流量。清场用 `reset` 一条搞定，避免现场手忙脚乱。

## 4. 指标口径（评委会问"这个数怎么来的"）

| 指标 | 公式 | 出处 |
|---|---|---|
| `fabric.throughput_gbps` | Σ 各 host `rx_gbps` | 业务实载 |
| `fabric.loss_pct` | `max(0, offered - SVC_CAP) / offered`，`SVC_CAP=1.5 Gbps` | 业务实例服务能力尾丢弃 |
| 无策略 | `offered = 攻击 + 业务` | 洪泛直接压到业务端 |
| Meter 限速 R | `allowed = min(offered, R)`，其余在交换机 meter 丢弃 | OpenFlow Meter（RFC 7014） |
| 清洗牵引 | `offered = 业务 + 3% × 攻击` | 清洗机柜 97% 过滤效率 |
| `fabric.avg_rtt_ms` | `1.25 + 0.2×负载 + 0.55×残余攻击 + 故障惩罚` | 排队长度的线性近似 |
| 机柜功耗 | 服务器 `251–750 W`（Dell R760 SPECpower）+ ToR `375–600 W`（Cisco Nexus 93180）+ 清洗 `0.600 + 0.0125·G` kW（Poseidon） | 公开硬件手册与学术基准 |
| 温升/PUE | `T_out = 24.0 + P / (ρ·c_p·V̇)`（ASHRAE TC 9.9），`COP = 0.0068·T_sup² + 0.0008·T_sup + 0.458`，`PUE = 1 + 1/COP + 0.05` | Moore et al. (2005)，clip 到 1.20–1.90 |
| 链路切换 | 无重路由 RTT +4.8 ms 且跨柜丢包 72%；重路由后 +2.4 ms、0 丢包 | 对比传统 STP 收敛（秒级） |

- `state.policies` 新增 `hybrid_guard`（防热乒乓核心层 `prio=320` 上游削峰）、`online_calibration`（在线热导自校准开关）；
- `state.forecast`（`TwinForecast`）包含 `recommended`（`meter` | `scrub` | `hybrid`）、`pingpong_risk` 及 `meter`/`scrub`/`hybrid` 三路 30s 推演结果；
- `state.calibration`（`TwinCalibration`）包含 `enabled`、`a2_g_th_est`、`b3_g_th_est`、`a2_drift_pct`、`b3_drift_pct`、`rmse_c`。

这些是**可解释的工程近似**，不是抓包实测值——答辩时必须这么讲（见手册 Q1/Q4 口径）。

## 5. 引擎切换契约（Day 6 用）

`NetworkEngine`（`backend/app/engine/base.py`）只有 6 个方法：
`start / stop / step(dt) / snapshot() / flows() / apply_command(action, params)` + `drain_alerts()`。
Day 6 的 `mininet_engine.py` 只要实现同一套方法，就能与 `SimEngine` 热切换：

- `snapshot()` 用 `iperf3` 的吞吐、`ovs-ofctl dump-flows` 的计数、`ping`/`--json` 的时延填充同一批字段；
- `flows()` 直接把 `ovs-ofctl dump-flows -O OpenFlow13` 解析成同结构；
- `apply_command()` 把 `set_meter_rate` / `mitigate_scrub` / `micro_isolate` / `enable_reroute` 翻译成 `ovs-ofctl` 命令。

前端与协议一行都不用改——这是 Day 1 就要把协议冻结的原因。
