"""Pure-Python simulator: the Day-1 engine and the on-stage fallback (备引擎).

Same wire protocol as the Mininet engine, so the front-end cannot tell them
apart. The model is deliberately small and explainable -- every number we put
on screen has to survive a judge asking "where does this come from?".

Engineering formulas
--------------------
business      : 0.55 Gbps/host + 0.08*sin(0.7t + phase), 万兆接入
attack edge   : flood arrives at leaf port ingress of the victim rack
  no policy   : offered = attack + business                     (全部压到业务端)
  meter rate R: allowed = min(offered, R)，其余在交换机上被 meter 丢弃
  scrubber    : 97 % 的洪泛被牵引至 Rack-B3 清洗，
                offered = business + 0.03 * attack               (清洗残差)
victim loss   : 业务实例服务能力 SVC_CAP = 1.5 Gbps，
                loss = max(0, offered - SVC_CAP) / offered      (尾丢弃)
lateral scan  : 0.06 Gbps probe burst, 48 kpps; isolate => DROP on s2-eth3
link failure  : 4 x 10G leaf->spine1 down; without reroute cross-rack loss 72 %,
                with SDN reroute traffic shifts to spine2 and RTT +2.4 ms (ECMP)
thermal       : P_rack = 1.15 + 0.06*Gb/s + 0.09*residual_Gb/s   [kW]
                T_in   = 24.0 + 0.8*(P - 1.6)                    [C]
                T_out  = T_in + 8.5 + 1.1*(P - 1.2)              [C]
                PUE    = 1.24 + 0.010*(T_out - 31.5)  clipped [1.20, 1.90]
"""
from __future__ import annotations

import math
import random
import time

from .. import topo
from ..protocol import (
    Alert, Attack, Fabric, Flow, Link, LinkState, Node, NodeStatus, Policies,
    Rack, Scan, Scope, Severity, StateData,
)
from .base import CommandRejected, NetworkEngine

BASE_HOST_GBPS = 0.55
SVC_CAP_GBPS = 1.5            # 被攻击业务实例的服务能力，超过即尾丢弃
SCRUB_EFFICIENCY = 0.97
SCAN_GBPS = 0.06
SPINE_FAIL_LOSS_PCT = 72.0
REROUTE_RTT_PENALTY_MS = 2.4


def _clip(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


class SimEngine(NetworkEngine):
    name = "sim"

    def __init__(self) -> None:
        self.t0 = time.time()
        self.tick = 0
        self._alerts: list[Alert] = []
        self._active: dict[str, Alert] = {}
        self._flow_state: dict[str, tuple[float, int, int]] = {}
        self._last_flow_tick: int = -1
        self._last_dt: float = 0.1
        self._rng = random.Random(2027)
        self._residual_gbps = 0.0
        self._offered_gbps = 0.0
        self._cleaned_gbps = 0.0
        self._dropped_gbps = 0.0
        self._scan_blocked = False
        self._rack_temp_out: dict[str, float] = {rid: 32.2 for rid in topo.RACK_IDS}
        self._auto_ddos_elapsed = 0.0
        self._auto_meter_cooldown = 0.0
        self._auto_scan_elapsed = 0.0
        self._auto_link_elapsed = 0.0
        self.reset()

    # ------------------------------------------------------------------ #
    # lifecycle
    # ------------------------------------------------------------------ #
    def start(self) -> None:
        self.t0 = time.time()

    def stop(self) -> None:
        pass

    def reset(self) -> dict:
        prev_pol = getattr(self, "policies", None)
        keep_auto = prev_pol.auto_pilot if prev_pol else False
        keep_thresh = prev_pol.thermal_threshold_c if prev_pol else 33.8
        self.policies = Policies(auto_pilot=keep_auto, thermal_threshold_c=keep_thresh)
        self.attack = Attack()
        self.scan = Scan()
        self.link_down: set[str] = set()
        self._flow_state.clear()
        self._last_flow_tick = -1
        self._residual_gbps = 0.0
        self._offered_gbps = 0.0
        self._cleaned_gbps = 0.0
        self._dropped_gbps = 0.0
        self._scan_blocked = False
        self._rack_temp_out = {rid: 32.2 for rid in topo.RACK_IDS}
        self._auto_ddos_elapsed = 0.0
        self._auto_meter_cooldown = 0.0
        self._auto_scan_elapsed = 0.0
        self._auto_link_elapsed = 0.0
        for aid in list(self._active):
            self._clear_alert(aid)
        self.tick = 0
        self.t0 = time.time()
        return {"reset": True}

    @property
    def uptime_s(self) -> float:
        return time.time() - self.t0

    # ------------------------------------------------------------------ #
    # model
    # ------------------------------------------------------------------ #
    def _business(self, host_id: str, t: float) -> float:
        idx = int(host_id[4:])
        return BASE_HOST_GBPS + 0.08 * math.sin(0.7 * t + idx * 0.9) \
            + self._rng.uniform(-0.012, 0.012)

    def step(self, dt_s: float) -> None:
        self.tick += 1
        self._last_dt = dt_s
        t = self.uptime_s

        # --- policy outcome on the victim path -------------------------
        # `offered` = what actually reaches the victim NIC after the policy,
        # `bad`     = the malicious share of it, `cleaned`/`dropped` describe
        #             where the rest went (scrubber vs meter drop).
        atk = self.attack
        bad = 0.0
        cleaned = 0.0
        dropped = 0.0
        offered = 0.0
        if atk.active:
            victim_biz = self._business(atk.target_host or "host3", t)
            demand = atk.intensity_gbps + victim_biz
            if self.policies.scrub:
                cleaned = atk.intensity_gbps * SCRUB_EFFICIENCY
                bad = atk.intensity_gbps - cleaned
                offered = victim_biz + bad
            elif self.policies.meter_rate_gbps is not None:
                allowed = min(demand, self.policies.meter_rate_gbps)
                dropped = demand - allowed
                offered = allowed
                bad = max(0.0, offered - victim_biz)
            else:
                offered = demand
                bad = atk.intensity_gbps
        self._residual_gbps = bad
        self._offered_gbps = offered
        self._cleaned_gbps = cleaned
        self._dropped_gbps = dropped

        # --- scan outcome ---------------------------------------------
        scan_blocked = self.scan.active and self.policies.isolate
        self._scan_blocked = scan_blocked

        # --- alerts ----------------------------------------------------
        if atk.active and not self.policies.scrub and self._residual_gbps > 0.5:
            self._raise("DDoS_FLOOD", Severity.critical,
                        f"DDoS 洪泛进入 {atk.target_host}，{atk.intensity_gbps:.1f} Gbps，"
                        f"业务丢包 {self._victim_drop_pct():.1f}%",
                        Scope(rack=atk.target_rack, u=18, node=atk.target_host,
                              port=atk.port))
        else:
            self._clear("DDoS_FLOOD")

        if self.scan.active and not scan_blocked:
            self._raise("LATERAL_SCAN", Severity.warning,
                        f"内网横向扫描：{self.scan.src_host} 高频探测相邻机柜（边界防火墙不可见）",
                        Scope(rack=self.scan.src_rack, u=self.scan.src_u,
                              node=self.scan.src_host, port="s2-eth3"))
        else:
            self._clear("LATERAL_SCAN")

        if self.link_down:
            self._raise("LINK_DOWN", Severity.critical,
                        f"核心链路故障：{len(self.link_down)} 条 leaf->spine1 中断",
                        Scope(link="spine1", node="spine1"))
        else:
            self._clear("LINK_DOWN")

        hot = self._hottest_rack()
        if hot and hot.pue > 1.62:
            self._raise("THERMAL_WARN", Severity.warning,
                        f"{hot.id} 机柜 PUE {hot.pue:.2f}、出风 {hot.temp_out_c:.1f}℃，"
                        f"网络过载正在转化为热负荷",
                        Scope(rack=hot.id))
        else:
            self._clear("THERMAL_WARN")

        self._update_thermal_inertia()
        if self.policies.auto_pilot:
            self._run_auto_pilot(dt_s)

    def _update_thermal_inertia(self) -> None:
        traffic = self._rack_traffic()
        for rid in topo.RACK_IDS:
            gb = traffic.get(rid, 0.0)
            power = 1.15 + 0.06 * gb + 0.09 * (
                self._residual_gbps if self.attack.target_rack == rid else 0.0
            ) + 0.11 * (self._dropped_gbps if self.attack.target_rack == rid else 0.0)
            _, target_out, _ = self._pue_of(power)
            cur = self._rack_temp_out.get(rid, target_out)
            alpha = 0.25 if target_out > cur else 0.16
            self._rack_temp_out[rid] = round(cur + alpha * (target_out - cur), 2)

    def _run_auto_pilot(self, dt_s: float) -> None:
        # 1) DDoS closed-loop: Stage 1 Dynamic Adaptive Meter -> Stage 2 Thermal-Triggered Scrubber
        if self.attack.active and not self.policies.scrub:
            self._auto_ddos_elapsed += dt_s
            self._auto_meter_cooldown += dt_s
            loss = self._victim_drop_pct()
            t_a2 = self._rack_temp_out.get(self.attack.target_rack or "A2", 32.2)
            t_b3 = self._rack_temp_out.get("B3", 32.1)

            if self._auto_ddos_elapsed >= 0.4 and self._auto_meter_cooldown >= 0.4:
                self._auto_meter_cooldown = 0.0
                if self.policies.meter_rate_gbps is None:
                    init_rate = _clip(max(2.0, self.attack.intensity_gbps * 0.42), 1.6, 5.5)
                    self.policies.meter_rate_gbps = round(init_rate, 2)
                elif loss > 3.0 and self.policies.meter_rate_gbps > 1.55:
                    # Closed-loop proportional convergence toward SVC_CAP_GBPS (1.5G)
                    step_down = max(0.15, (self.policies.meter_rate_gbps - 1.50) * 0.35)
                    self.policies.meter_rate_gbps = round(
                        max(1.52, self.policies.meter_rate_gbps - step_down), 2
                    )
                self.policies.auto_decision_reason = (
                    f"[动态自适应限流] 实时丢包 {loss:.1f}% · Rack-A2 {t_a2:.1f}°C -> "
                    f"自动收敛 OpenFlow Meter 至 {self.policies.meter_rate_gbps:.2f} Gbps"
                )

            if self._auto_ddos_elapsed >= 1.6 and t_a2 >= self.policies.thermal_threshold_c:
                self.policies.scrub = True
                self.policies.meter_rate_gbps = None
                self.policies.auto_decision_reason = (
                    f"[热力学越限触发] Rack-A2 出风温 {t_a2:.1f}°C ≥ {self.policies.thermal_threshold_c:.1f}°C 红线 "
                    f"-> 自动牵引至低温清洗机柜 Rack-B3 ({t_b3:.1f}°C)"
                )
        else:
            self._auto_ddos_elapsed = 0.0
            self._auto_meter_cooldown = 0.0

        # 2) East-West Scan closed-loop micro-segmentation
        if self.scan.active and not self.policies.isolate:
            self._auto_scan_elapsed += dt_s
            if self._auto_scan_elapsed >= 1.2:
                self.policies.isolate = True
                self.policies.auto_decision_reason = (
                    "[自动安全闭环] 检测到 host3 (Rack-A2 18U) 48 kpps 横向扫描 "
                    "-> 自动下发 s2-eth3 DROP 微隔离 (host4 零误伤)"
                )
        else:
            self._auto_scan_elapsed = 0.0

        # 3) Spine-1 Failure millisecond OFPGT_FF fast failover
        if self.link_down and not self.policies.reroute:
            t_b2 = self._rack_temp_out.get("B2", 32.2)
            ms = self._calc_failover_ms()
            self.policies.reroute = True
            self.policies.last_failover_ms = ms
            self.policies.auto_decision_reason = (
                f"[OpenFlow OFPGT_FF 毫秒级快切] 检测到 Spine-1 物理 LOS 中断，"
                f"本地倒换至低温 Spine-2 (Rack-B2, {t_b2:.1f}°C) · 切换耗时 {ms:.1f} ms"
            )
            self._auto_link_elapsed = 0.0
        else:
            self._auto_link_elapsed = 0.0

    def _victim_drop_pct(self) -> float:
        """Tail-drop at the victim's service rate.

        The business VM/app can serve SVC_CAP_GBPS; anything the policy still
        lets through above that is what the judge sees as 丢包率.
        """
        if not self.attack.active:
            return 0.0
        offered = max(self._offered_gbps, 1e-6)
        excess = max(0.0, offered - SVC_CAP_GBPS)
        return _clip(excess / offered * 100.0, 0.0, 99.9)

    # ------------------------------------------------------------------ #
    # snapshot
    # ------------------------------------------------------------------ #
    def _rack_traffic(self) -> dict[str, float]:
        t = self.uptime_s
        acc = {rid: 0.0 for rid in topo.RACK_IDS}
        for rack, info in topo.ACCESS.items():
            for h in info["hosts"]:
                acc[rack] += self._business(h, t)
        if self.attack.active and self.attack.target_rack:
            acc[self.attack.target_rack] += self._residual_gbps
        return acc

    def _hottest_rack(self) -> Rack | None:
        racks = self._racks_block()
        return max(racks, key=lambda r: r.pue) if racks else None

    def _calc_failover_ms(self) -> float:
        """Real-time BFD + OFPGT_FF failover latency from live fabric RTT."""
        t = self.uptime_s
        all_hosts = [h for info in topo.ACCESS.values() for h in info["hosts"]]
        biz_total = sum(self._business(h, t) for h in all_hosts)
        live_rtt = 1.25 + 0.2 * (biz_total / 8.0)
        return round(30.0 + 1.5 + 2.0 * live_rtt + self._rng.uniform(0.4, 2.6), 1)

    @staticmethod
    def _calc_pue(t_out: float) -> float:
        excess = max(0.0, t_out - 32.5)
        return _clip(
            1.24 + 0.010 * (t_out - 31.5) + 0.025 * excess + 0.006 * (excess ** 2),
            1.20,
            1.90,
        )

    def _pue_of(self, power_kw: float) -> tuple[float, float, float]:
        t_in = 24.0 + 0.8 * (power_kw - 1.6)
        t_out = t_in + 8.5 + 1.1 * (power_kw - 1.2)
        pue = self._calc_pue(t_out)
        return round(t_in, 1), round(t_out, 1), round(pue, 2)

    def _racks_block(self) -> list[Rack]:
        traffic = self._rack_traffic()
        out = []
        for rid in topo.RACK_IDS:
            gb = traffic.get(rid, 0.0)
            power = 1.15 + 0.06 * gb + 0.09 * (
                self._residual_gbps if self.attack.target_rack == rid else 0.0) + 0.11 * (
                self._dropped_gbps if self.attack.target_rack == rid else 0.0)
            t_in, steady_out, _ = self._pue_of(power)
            t_out = round(self._rack_temp_out.get(rid, steady_out), 1)
            pue = round(self._calc_pue(t_out), 2)
            if rid in topo.ACCESS:
                host_list = topo.ACCESS[rid]["hosts"]
                out.append(Rack(id=rid, role="access", leaf=topo.ACCESS[rid]["leaf"],
                                hosts=host_list, power_kw=round(power, 2),
                                temp_in_c=t_in, temp_out_c=t_out, pue=pue))
            else:
                role = {"B1": "spine", "B2": "spine", "B3": "scrubber",
                        "B4": "border"}[rid]
                out.append(Rack(id=rid, role=role, leaf=None, hosts=[],
                                power_kw=round(power, 2), temp_in_c=t_in,
                                temp_out_c=t_out, pue=pue))
        return out

    def snapshot(self) -> StateData:
        t = self.uptime_s
        nodes: list[Node] = []
        host_rx: dict[str, float] = {}
        for nid, (rack, u) in topo.U_MAP.items():
            kind = topo.NODE_KIND[nid]
            node = Node(id=nid, kind=kind, rack=rack, u=u, ip=topo.NODE_IP[nid],
                        port=topo.HOST_PORT[nid][1] if nid in topo.HOST_PORT else None)
            if kind == "host":
                rx = self._business(nid, t)
                drop = 0.0
                rtt = 1.2 + 0.05 * self._rng.random()
                if self.attack.active and nid == self.attack.target_host:
                    rx = self._offered_gbps
                    drop = self._victim_drop_pct()
                    rtt += self._residual_gbps * 0.9
                if self.scan.active and nid == self.scan.src_host:
                    rx += SCAN_GBPS
                    rtt += 0.4
                node.rx_gbps = round(rx, 2)
                node.tx_gbps = round(rx * 0.72, 2)
                node.drop_pct = round(drop, 2)
                node.rtt_ms = round(rtt, 2)
                host_rx[nid] = rx
                if self.attack.active and nid == self.attack.target_host:
                    node.status = (NodeStatus.isolated if self.policies.scrub
                                   else NodeStatus.attacked)
                elif self.scan.active and nid == self.scan.src_host and self.policies.isolate:
                    node.status = NodeStatus.isolated
                elif drop > 1:
                    node.status = NodeStatus.congested
            elif kind in ("spine", "scrubber", "border"):
                if nid in ("spine1", "spine2"):
                    down = f"leaf1-{nid}" in self.link_down
                    total = sum(host_rx.values()) / len(host_rx) * 4
                    if self.policies.scrub and nid == "spine1" and self.attack.active:
                        total += self._cleaned_gbps
                    node.status = NodeStatus.down if down else NodeStatus.normal
                    node.rx_gbps = round(0.0 if down else total * 0.5, 2)
                elif nid == "scrubber":
                    load = self._cleaned_gbps if self.attack.active else 0.0
                    node.rx_gbps = round(load, 2)
                    node.status = NodeStatus.normal if load else NodeStatus.normal
                else:
                    node.rx_gbps = round(sum(host_rx.values()) * 0.18, 2)
                node.rtt_ms = 0.4
            else:  # leaf
                agg = sum(host_rx[h] for h in topo.ACCESS[rack]["hosts"])
                node.rx_gbps = round(agg, 2)
                node.tx_gbps = round(agg * 0.95, 2)
                node.rtt_ms = 0.6
                node.drop_pct = round(self._victim_drop_pct() if (
                    self.attack.active and rack == self.attack.target_rack) else 0.0, 2)
                if self.attack.active and rack == self.attack.target_rack:
                    node.status = NodeStatus.attacked
                elif self.policies.isolate and rack == "A2":
                    node.status = NodeStatus.isolated
            nodes.append(node)

        links: list[Link] = []
        fabric_gbps = 0.0
        for lid, a, b, kind in topo.LINKS:
            cap = topo.LINK_CAPACITY_GBPS
            util = 0.0
            state = LinkState.up
            note = ""
            if lid in self.link_down:
                links.append(Link(id=lid, a=a, b=b, capacity_gbps=cap, util_pct=0.0,
                                  state=LinkState.down, note="link down (Spine-1 故障)"))
                continue
            if kind == "access":
                host = a
                util = host_rx.get(host, 0.0) / cap * 100.0
            elif kind == "fabric":
                leaf = a
                rack = next(r for r, i in topo.ACCESS.items() if i["leaf"] == leaf)
                leaf_gb = sum(host_rx[h] for h in topo.ACCESS[rack]["hosts"])
                util = leaf_gb / len(topo.SPINES) / cap * 100.0
                if b == "spine2" and self.policies.reroute and self.link_down:
                    util = util * 2.0 if util else 0.0
                    note = "ECMP 重路由承载"
            elif kind == "north":
                util = sum(host_rx.values()) * 0.12 / cap * 100.0
            elif kind == "scrub":
                if self.attack.active and self.policies.scrub and b == "scrubber":
                    util = self._cleaned_gbps / cap * 100.0
                    state = LinkState.cleaning
                    note = "DDoS 流量牵引至 Rack-B3 清洗"
                elif self.attack.active and not self.policies.scrub and a == "spine1":
                    util = self._residual_gbps / cap * 100.0
            if state != LinkState.cleaning:
                if util >= 85:
                    state = LinkState.congested
                elif util >= 60:
                    state = LinkState.high
                else:
                    state = LinkState.up
            fabric_gbps += util / 100.0 * cap
            links.append(Link(id=lid, a=a, b=b, capacity_gbps=cap,
                              util_pct=round(_clip(util, 0, 100), 1),
                              state=state, note=note))

        biz_total = sum(host_rx.values())
        loss = self._victim_drop_pct() if self.attack.active else 0.0
        if self.link_down and not self.policies.reroute:
            loss = max(loss, SPINE_FAIL_LOSS_PCT * 0.35)
        rtt = 1.25 + 0.2 * (biz_total / 8.0)
        if self.attack.active:
            rtt += self._residual_gbps * 0.55
        if self.link_down:
            rtt += 0.6 if self.policies.reroute else 4.8
        fabric = Fabric(
            throughput_gbps=round(biz_total, 2),
            avg_rtt_ms=round(rtt, 2),
            loss_pct=round(_clip(loss, 0, 99.9), 2),
            flows_active=len(self.flows()),
            links_down=len(self.link_down),
            clients=0,
        )
        return StateData(
            engine=self.name, tick=self.tick, uptime_s=round(t, 1),
            fabric=fabric, policies=self.policies.model_copy(),
            attack=self.attack.model_copy(), scan=self.scan.model_copy(),
            racks=self._racks_block(), nodes=nodes, links=links,
            alerts=[a.model_copy() for a in self._active.values()],
        )

    # ------------------------------------------------------------------ #
    # OpenFlow table
    # ------------------------------------------------------------------ #
    def flows(self) -> list[Flow]:
        entries: list[dict] = [
            {
                "id": "base-leaf2-h3", "table": 0, "priority": 20, "cookie": "0x10",
                "match": {"switch": "leaf2", "eth_type": "0x0800", "ipv4_dst": "10.0.2.3"},
                "actions": [{"output": "s2-eth3 (host3)"}],
                "purpose": "基础业务转发：leaf2 → host3 (18U)",
            },
            {
                "id": "base-leaf2-h4", "table": 0, "priority": 20, "cookie": "0x10",
                "match": {"switch": "leaf2", "eth_type": "0x0800", "ipv4_dst": "10.0.2.4"},
                "actions": [{"output": "s2-eth4 (host4)"}],
                "purpose": "基础业务转发：leaf2 → host4 (30U 对照机)",
            },
            {
                "id": "base-leaf-local", "table": 0, "priority": 20, "cookie": "0x10",
                "match": {"switch": "leaf1/3/4", "eth_type": "0x0800", "ipv4_dst": "10.0.{1,3,4}.0/24"},
                "actions": [{"output": "LOCAL_HOST_PORTS"}],
                "purpose": "基础业务转发：其余 3 机柜主机直连 (6 条聚合)",
            },
            {
                "id": "base-spine-fabric", "table": 0, "priority": 10, "cookie": "0x10",
                "match": {"switch": "spine1/2", "eth_type": "0x0800", "ipv4_dst": "10.0.0.0/16"},
                "actions": [{"group": "ECMP(leaf1..leaf4)"}],
                "purpose": "基础骨干转发：Spine ↔ Leaf 子网路由",
            },
            {
                "id": "base-leaf-uplink", "table": 0, "priority": 10, "cookie": "0x10",
                "match": {"switch": "leaf1..4", "eth_type": "0x0800"},
                "actions": [{"output": "spine1 (port 1)"}],
                "purpose": "基础跨机柜转发：Leaf 默认上联 Spine-1",
            },
            {
                "id": "table-miss", "table": 0, "priority": 0, "cookie": "0x0",
                "match": {}, "actions": [{"output": "CONTROLLER"}],
                "purpose": "table-miss / packet-in",
            },
        ]
        atk = self.attack
        if atk.active:
            dst = topo.NODE_IP.get(atk.target_host or "host3")
            if self.policies.scrub:
                entries.append({
                    "id": "scrub-steer", "table": 0, "priority": 300, "cookie": "0x3e9",
                    "match": {"eth_type": 0x0800, "ipv4_dst": dst},
                    "actions": [{"set_field": {"tunnel_id": 100}},
                                {"output": "spine1-scrubber"}],
                    "purpose": "DDoS 牵引至 Rack-B3 清洗机柜",
                })
            if self.policies.meter_rate_gbps is not None and not self.policies.scrub:
                entries.append({
                    "id": "meter-rate", "table": 0, "priority": 200, "cookie": "0x3ea",
                    "match": {"in_port": atk.port or "s2-eth3", "eth_type": 0x0800,
                              "ipv4_dst": dst},
                    "actions": [{"meter_id": "meter-1",
                                 "rate_gbps": self.policies.meter_rate_gbps},
                                {"output": "spine1"}],
                    "purpose": "OpenFlow Meter 限速（RFC 7014 / OF1.3）",
                })
        if self.scan.active and self.policies.isolate:
            entries.append({
                "id": "micro-isolate", "table": 0, "priority": 400, "cookie": "0x3eb",
                "match": {"in_port": "s2-eth3", "eth_type": 0x0800, "ip_proto": 6},
                "actions": [{"drop": True}],
                "purpose": f"端口级微隔离：阻断 {self.scan.src_host} 横向探测",
            })
        if self.policies.reroute:
            entries.append({
                "id": "ecmp-reroute", "table": 0, "priority": 15, "cookie": "0x3ec",
                "match": {"eth_type": 0x0800},
                "actions": [{"group": "OFPGT_FF(watch:1->out:2)"}],
                "purpose": "Spine-1 故障 OFPGT_FF 毫秒级 ECMP 快速倒换 -> Spine-2",
            })

        out: list[Flow] = []
        now = self.uptime_s
        should_advance = self.tick != self._last_flow_tick
        all_hosts = [h for info in topo.ACCESS.values() for h in info["hosts"]]
        for e in entries:
            created, pkts, _ = self._flow_state.get(e["id"], (now, 0, 0))
            if e["id"] == "table-miss":
                pps = 120
            elif e["id"] == "base-leaf2-h3":
                if self.scan.active and self.policies.isolate:
                    pps = 0
                else:
                    h3_gb = self._business("host3", now) + (self._residual_gbps if atk.active else 0.0)
                    pps = int(h3_gb * 82000)
            elif e["id"] == "base-leaf2-h4":
                pps = int(self._business("host4", now) * 82000)
            elif e["id"] == "base-leaf-local":
                other_gb = sum(
                    self._business(h, now)
                    for h in all_hosts
                    if h not in ("host3", "host4")
                )
                pps = int(other_gb * 82000)
            elif e["id"] == "base-spine-fabric":
                pps = int(sum(self._business(h, now) for h in all_hosts) * 58000)
            elif e["id"] == "base-leaf-uplink":
                pps = 0 if self.link_down else int(sum(self._business(h, now) for h in all_hosts) * 46000)
            elif e["id"] == "meter-rate":
                pps = int((self._residual_gbps + 0.4) * 82000)
            elif e["id"] == "scrub-steer":
                pps = int(self._cleaned_gbps * 82000)
            elif e["id"] == "micro-isolate":
                pps = 48000 if self.scan.active else 0
            else:
                pps = int(sum(h for h in [BASE_HOST_GBPS] * 8) * 42000)
            if should_advance or e["id"] not in self._flow_state:
                pkts += int(pps * self._last_dt)
            self._flow_state[e["id"]] = (created, pkts, 0)
            out.append(Flow(table=e["table"], priority=e["priority"],
                            cookie=e["cookie"], match=e["match"],
                            actions=e["actions"], packet_count=pkts,
                            byte_count=pkts * 640,
                            duration_s=round(now - created, 1),
                            purpose=e["purpose"]))
        self._last_flow_tick = self.tick
        out.sort(key=lambda f: (f.priority, 1 if f.cookie.startswith("0x3e") else 0), reverse=True)
        live = {e["id"] for e in entries}
        for fid in list(self._flow_state):
            if fid not in live:
                del self._flow_state[fid]
        return out

    # ------------------------------------------------------------------ #
    # commands
    # ------------------------------------------------------------------ #
    def _clear_ddos(self) -> None:
        self.attack = Attack()
        self.policies.scrub = False
        self.policies.meter_rate_gbps = None
        self._residual_gbps = 0.0
        self._offered_gbps = 0.0
        self._cleaned_gbps = 0.0
        self._dropped_gbps = 0.0
        self._auto_ddos_elapsed = 0.0
        self._auto_meter_cooldown = 0.0
        self._clear_alert("ddos")

    def _clear_scan(self) -> None:
        self.scan = Scan()
        self.policies.isolate = False
        self._scan_blocked = False
        self._auto_scan_elapsed = 0.0
        self._clear_alert("scan")

    def _clear_link_failure(self) -> None:
        self.link_down.clear()
        self.policies.reroute = False
        self.policies.last_failover_ms = None
        self._auto_link_elapsed = 0.0
        self._clear_alert("link")

    def apply_command(self, action: str, params: dict) -> dict:
        if action == "inject_ddos":
            rack = str(params.get("target_rack", "A2"))
            if rack not in topo.ACCESS:
                raise CommandRejected("bad_param", f"未知机柜 {rack}")
            gbps = float(params.get("intensity_gbps", 8.0))
            if not 0.1 <= gbps <= 100:
                raise CommandRejected("bad_param", "攻击强度需在 0.1–100 Gbps")
            self._clear_scan()
            self._clear_link_failure()
            was_active = self.attack.active
            host = topo.ACCESS[rack]["hosts"][0]
            self.attack = Attack(active=True, intensity_gbps=gbps,
                                 target_host=host, target_rack=rack,
                                 port=topo.HOST_PORT[host][1])
            if was_active:
                self._auto_ddos_elapsed = 0.0
                self._auto_meter_cooldown = 0.0
                if self.policies.scrub or self.policies.auto_pilot:
                    self.policies.scrub = False
                    self.policies.meter_rate_gbps = self.policies.meter_rate_gbps or 2.0
            else:
                self.policies.scrub = False
            return {"target_host": host, "target_rack": rack,
                    "port": topo.HOST_PORT[host][1],
                    "intensity_gbps": gbps}

        if action == "inject_scan":
            host = str(params.get("src_host", "host3"))
            if host not in topo.NODE_KIND or topo.NODE_KIND[host] != "host":
                raise CommandRejected("bad_param", f"未知主机 {host}")
            self._clear_ddos()
            self._clear_link_failure()
            rack, u = topo.U_MAP[host]
            dsts = [h for h in topo.NODE_IP if h.startswith("host") and h != host]
            self.scan = Scan(active=True, src_host=host, src_rack=rack, src_u=u,
                             dst_hosts=dsts)
            self.policies.isolate = False
            return {"src_host": host, "src_rack": rack, "src_u": u,
                    "dst_hosts": dsts, "pps": 48000}

        if action == "inject_link_failure":
            target = str(params.get("link", "spine1"))
            if target == "spine1":
                self._clear_ddos()
                self._clear_scan()
                self.link_down = set(topo.SPINE1_LINKS)
                if self.policies.auto_pilot:
                    t_b2 = self._rack_temp_out.get("B2", 32.2)
                    ms = self._calc_failover_ms()
                    self.policies.reroute = True
                    self.policies.last_failover_ms = ms
                    self.policies.auto_decision_reason = (
                        f"[OpenFlow OFPGT_FF 毫秒级快切] 检测到 Spine-1 物理 LOS 中断，"
                        f"本地倒换至低温 Spine-2 (Rack-B2, {t_b2:.1f}°C) · 切换耗时 {ms:.1f} ms"
                    )
                else:
                    self.policies.reroute = False
                    self.policies.last_failover_ms = None
                return {"links_down": sorted(self.link_down)}
            lid = str(params.get("link_id", ""))
            if lid not in topo.LINK_KIND:
                raise CommandRejected("bad_param", f"未知链路 {lid}")
            self.link_down = {lid}
            return {"links_down": [lid]}

        if action == "set_meter_rate":
            rate = params.get("rate_gbps", None)
            if rate is None:
                self.policies.meter_rate_gbps = None
                return {"meter_rate_gbps": None}
            rate = float(rate)
            if not 0.1 <= rate <= 10:
                raise CommandRejected("bad_param", "限速阈值需在 0.1–10 Gbps")
            self.policies.meter_rate_gbps = rate
            return {"meter_rate_gbps": rate}

        if action == "mitigate_scrub":
            self.policies.scrub = bool(params.get("enabled", True))
            if self.policies.scrub:
                self.policies.meter_rate_gbps = None
            return {"scrub": self.policies.scrub,
                    "scrub_rack": "B3", "efficiency": SCRUB_EFFICIENCY}

        if action == "micro_isolate":
            self.policies.isolate = bool(params.get("enabled", True))
            return {"isolate": self.policies.isolate,
                    "match": {"in_port": "s2-eth3", "ip_proto": 6},
                    "action": "DROP"}

        if action == "enable_reroute":
            self.policies.reroute = bool(params.get("enabled", True))
            return {"reroute": self.policies.reroute, "target": "spine2",
                    "rtt_penalty_ms": REROUTE_RTT_PENALTY_MS}

        if action == "set_auto_pilot":
            enabled = bool(params.get("enabled", True))
            self.policies.auto_pilot = enabled
            if "thermal_threshold_c" in params:
                self.policies.thermal_threshold_c = float(params["thermal_threshold_c"])
            self._auto_ddos_elapsed = 0.0
            self._auto_meter_cooldown = 0.0
            self._auto_scan_elapsed = 0.0
            self._auto_link_elapsed = 0.0
            if not enabled:
                self.policies.auto_decision_reason = ""
            else:
                self.policies.auto_decision_reason = (
                    f"[自动闭环护航已启用] 热保护红线 {self.policies.thermal_threshold_c:.1f}°C · 实时监控中"
                )
            return {
                "auto_pilot": self.policies.auto_pilot,
                "thermal_threshold_c": self.policies.thermal_threshold_c,
            }

        if action == "set_engine":
            name = str(params.get("engine", "sim"))
            if name != "sim":
                raise CommandRejected(
                    "engine_unavailable",
                    "mininet 引擎在 Day 6 接入，本版本仅 sim 可用（协议已预留）")
            return {"engine": "sim"}

        if action == "reset":
            return self.reset()

        raise CommandRejected("unknown_action", f"未知指令 {action}")

    # ------------------------------------------------------------------ #
    # alerts
    # ------------------------------------------------------------------ #
    def _raise(self, code: str, sev: Severity, msg: str, scope: Scope) -> None:
        if code in self._active:
            self._active[code].message = msg
            return
        alert = Alert(id=f"{code}-{len(self._alerts) + 1}", severity=sev,
                      code=code, message=msg, scope=scope)
        self._active[code] = alert
        self._alerts.append(alert)

    def _clear_alert(self, code: str) -> None:
        alert = self._active.pop(code, None)
        if alert:
            cleared = alert.model_copy(update={"cleared": True})
            self._alerts.append(cleared)

    def _clear(self, code: str) -> None:
        self._clear_alert(code)

    def drain_alerts(self) -> list[Alert]:
        out, self._alerts = self._alerts, []
        return out