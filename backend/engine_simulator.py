from __future__ import annotations

import random
from datetime import datetime
from engine_base import NetworkEngine
from models import (
    CommandRequest,
    ComparisonMetrics,
    DeviceUnit,
    EventLog,
    FlowRule,
    LinkInfo,
    PolicyState,
    PortInfo,
    RackInfo,
    SystemSnapshot,
    TelemetryPoint,
)


def _now_str() -> str:
    return datetime.now().strftime("%H:%M:%S")


class SimulatorEngine(NetworkEngine):
    """Deterministic + organic-jitter Python simulation engine for 8-rack Leaf-Spine DCIM."""

    def __init__(self, lan_urls: dict[str, str] | None = None) -> None:
        self.lan_urls = lan_urls or {}
        self._log_seq = 1
        self.active_scenario: str = "normal"
        self.view_mode: str = "physical"
        self.focused_rack: str | None = None
        self.policies = PolicyState()
        self.event_logs: list[EventLog] = []
        self.telemetry_history: list[TelemetryPoint] = []
        self._flow_pkt_base: dict[str, int] = {
            "base_fwd": 54_300_000,
            "meter": 0,
            "scrubber": 0,
            "micro_seg": 0,
            "reroute": 0,
        }
        self._init_history()
        self._add_log("info", "DCIM + SDN Digital Twin simulator initialized (OpenFlow 1.3)")

    def _init_history(self) -> None:
        self.telemetry_history = []
        for _ in range(25):
            self.telemetry_history.append(
                TelemetryPoint(
                    timestamp=_now_str(),
                    throughput_mbps=round(random.uniform(1320, 1440), 1),
                    latency_ms=round(random.uniform(2.0, 2.4), 2),
                    packet_loss_pct=round(random.uniform(0.01, 0.03), 3),
                    active_rules=128,
                    pue=1.22,
                )
            )

    def _add_log(self, level: str, message: str) -> None:
        entry = EventLog(
            id=self._log_seq,
            timestamp=_now_str(),
            level=level,  # type: ignore[arg-type]
            message=message,
        )
        self._log_seq += 1
        self.event_logs = [entry, *self.event_logs][:20]

    async def reset(self) -> SystemSnapshot:
        self.active_scenario = "normal"
        self.focused_rack = None
        self.policies = PolicyState()
        self._flow_pkt_base["meter"] = 0
        self._flow_pkt_base["scrubber"] = 0
        self._flow_pkt_base["micro_seg"] = 0
        self._flow_pkt_base["reroute"] = 0
        self._add_log("info", "Baseline restored: all OpenFlow mitigation rules cleared")
        await self.tick()
        return self.get_snapshot()

    async def apply_command(self, cmd: CommandRequest) -> SystemSnapshot:
        action = cmd.action
        val = cmd.value

        if action == "reset":
            return await self.reset()

        if action == "inject_scenario":
            scenario = str(val or "normal")
            if scenario not in ("normal", "ddos", "east_west_scan", "spine_failure"):
                scenario = "normal"
            self.active_scenario = scenario
            self.policies.divert_scrubber = False
            self.policies.micro_segmentation = False
            self.policies.dynamic_reroute = False

            if scenario == "ddos":
                self.focused_rack = "Rack-A2"
                self._add_log(
                    "critical",
                    f"DDoS Flood injected ({self.policies.attack_rate_gbps:.0f} Gbps): Rack-B4 (edge1) -> Rack-A2 (h3)",
                )
            elif scenario == "east_west_scan":
                self.focused_rack = "Rack-A2"
                self._add_log(
                    "critical",
                    "East-West Port Scan detected: h3 (10.0.2.3, Rack-A2 18U) probing Rack-A3 (h5)",
                )
            elif scenario == "spine_failure":
                self.focused_rack = "Rack-B1"
                self._add_log(
                    "critical",
                    "Core Link Down: Spine-1 (Rack-B1) optical uplink lost; congestion on Spine-2",
                )
            else:
                self.focused_rack = None
                self._add_log("info", "Switched to Normal Baseline traffic")

        elif action == "set_attack_rate":
            rate = max(5.0, min(80.0, float(val)))
            self.policies.attack_rate_gbps = rate
            self._add_log("warning", f"Attack intensity adjusted to {rate:.0f} Gbps")

        elif action == "set_meter_limit":
            limit = max(100.0, min(2000.0, float(val)))
            self.policies.meter_limit_mbps = limit
            self._add_log(
                "success",
                f"OpenFlow MeterMod executed: edge1/s2 rate-limit set to {limit:.0f} Mbps",
            )

        elif action == "toggle_scrubber":
            enabled = bool(val) if val is not None else not self.policies.divert_scrubber
            self.policies.divert_scrubber = enabled
            if enabled:
                self._add_log(
                    "success",
                    "OpenFlow FlowMod executed: redirect Rack-B4 -> Rack-B3 (Scrubber 10.0.99.10)",
                )
            else:
                self._add_log("warning", "Scrubber traffic diversion disabled")

        elif action == "toggle_micro_segmentation":
            enabled = bool(val) if val is not None else not self.policies.micro_segmentation
            self.policies.micro_segmentation = enabled
            if enabled:
                self.focused_rack = "Rack-A2"
                self._add_log(
                    "success",
                    "OpenFlow FlowMod executed: s2 DROP in_port=3 (10.0.2.3) [Micro-Segmentation]",
                )
            else:
                self._add_log("warning", "Port micro-segmentation rule removed on s2-eth3")

        elif action == "toggle_dynamic_reroute":
            enabled = bool(val) if val is not None else not self.policies.dynamic_reroute
            self.policies.dynamic_reroute = enabled
            if enabled:
                self._add_log(
                    "success",
                    "OpenFlow FlowMod executed: failover path migrated Spine-1 -> Spine-2 (ECMP)",
                )
            else:
                self._add_log("warning", "SDN dynamic reroute disabled")

        elif action == "set_view_mode":
            mode = str(val or "physical")
            self.view_mode = "xray" if mode == "xray" else "physical"
            self._add_log("info", f"Viewport switched to {self.view_mode.upper()} mode")

        elif action == "focus_rack":
            self.focused_rack = str(val) if val else None

        await self.tick()
        return self.get_snapshot()

    async def tick(self) -> None:
        self._flow_pkt_base["base_fwd"] += random.randint(12_000, 22_000)
        if self.active_scenario == "ddos":
            if self.policies.meter_limit_mbps < 1800:
                self._flow_pkt_base["meter"] += random.randint(4_000, 9_000)
            if self.policies.divert_scrubber:
                self._flow_pkt_base["scrubber"] += random.randint(18_000, 32_000)
        if self.active_scenario == "east_west_scan" and self.policies.micro_segmentation:
            self._flow_pkt_base["micro_seg"] += random.randint(2_500, 5_000)
        if self.active_scenario == "spine_failure" and self.policies.dynamic_reroute:
            self._flow_pkt_base["reroute"] += random.randint(10_000, 18_000)

        metrics = self._compute_metrics()
        self.telemetry_history = [*self.telemetry_history, metrics][-30:]

    def _compute_metrics(self) -> TelemetryPoint:
        sc = self.active_scenario
        pol = self.policies
        jitter = random.uniform(-0.04, 0.04)

        if sc == "normal":
            tp = 1410.0 * (1 + jitter)
            lat = 2.2 + random.uniform(-0.15, 0.2)
            loss = 0.02 + random.uniform(0.0, 0.01)
            rules = 128
            pue = 1.22
        elif sc == "ddos":
            attack_scale = pol.attack_rate_gbps / 40.0
            if pol.divert_scrubber:
                tp = 1460.0 * (1 + jitter)
                lat = 2.6 + random.uniform(-0.15, 0.25)
                loss = 0.30 + random.uniform(-0.05, 0.08)
                rules = 134
                pue = 1.25
            else:
                meter_factor = max(0.25, min(1.0, pol.meter_limit_mbps / 1500.0))
                tp = (1400.0 + 3800.0 * attack_scale * meter_factor) * (1 + jitter)
                lat = 78.0 * attack_scale * (0.45 + 0.55 * meter_factor) + random.uniform(-3, 4)
                loss = min(68.0, 41.8 * attack_scale * (0.35 + 0.65 * meter_factor))
                rules = 131
                pue = round(1.28 + 0.08 * attack_scale * meter_factor, 2)
        elif sc == "east_west_scan":
            if pol.micro_segmentation:
                tp = 1380.0 * (1 + jitter)
                lat = 2.3 + random.uniform(-0.1, 0.15)
                loss = 0.04 + random.uniform(0.0, 0.02)
                rules = 132
                pue = 1.22
            else:
                tp = 2150.0 * (1 + jitter)
                lat = 18.4 + random.uniform(-1.2, 1.8)
                loss = 6.8 + random.uniform(-0.5, 0.8)
                rules = 129
                pue = 1.26
        else:  # spine_failure
            if pol.dynamic_reroute:
                tp = 1395.0 * (1 + jitter)
                lat = 2.8 + random.uniform(-0.15, 0.2)
                loss = 0.10 + random.uniform(0.0, 0.05)
                rules = 136
                pue = 1.24
            else:
                tp = 620.0 * (1 + jitter)
                lat = 48.5 + random.uniform(-3.0, 4.0)
                loss = 28.4 + random.uniform(-1.5, 2.0)
                rules = 124
                pue = 1.21

        return TelemetryPoint(
            timestamp=_now_str(),
            throughput_mbps=round(tp, 1),
            latency_ms=round(max(0.5, lat), 2),
            packet_loss_pct=round(max(0.0, loss), 2),
            active_rules=rules,
            pue=pue,
        )

    def _build_racks(self) -> list[RackInfo]:
        sc = self.active_scenario
        pol = self.policies

        ddos_active = sc == "ddos" and not pol.divert_scrubber
        ddos_mitigated = sc == "ddos" and pol.divert_scrubber
        scan_active = sc == "east_west_scan" and not pol.micro_segmentation
        scan_isolated = sc == "east_west_scan" and pol.micro_segmentation
        spine_down = sc == "spine_failure"
        spine_rerouted = sc == "spine_failure" and pol.dynamic_reroute

        def make_leaf_rack(
            rack_id: str,
            col: int,
            sw_id: str,
            h_a: tuple[str, str],
            h_b: tuple[str, str],
        ) -> RackInfo:
            rack_status = "normal"
            badge = ""
            temp_c = 23.4 + col * 0.2
            power_kw = 4.1 + col * 0.1

            sw_status = "normal"
            ha_status = "normal"
            hb_status = "normal"
            eth3_status = "up"
            eth3_rx = 185.0
            eth3_drop = 0

            if rack_id == "Rack-A2":
                if ddos_active:
                    rack_status = "attack"
                    badge = "DDoS Alert"
                    sw_status = "warning"
                    ha_status = "attack"
                    eth3_status = "warning"
                    eth3_rx = round(self.policies.attack_rate_gbps * 120.0, 1)
                    eth3_drop = 14820
                    temp_c = 31.8
                    power_kw = 6.9
                elif ddos_mitigated:
                    rack_status = "normal"
                    badge = "Protected"
                    temp_c = 24.6
                    power_kw = 4.5
                elif scan_active:
                    rack_status = "attack"
                    badge = "Port Scan"
                    sw_status = "warning"
                    ha_status = "attack"
                    eth3_status = "warning"
                    eth3_rx = 940.0
                    temp_c = 27.4
                    power_kw = 5.3
                elif scan_isolated:
                    rack_status = "isolated"
                    badge = "s2-eth3 Isolated"
                    sw_status = "warning"
                    ha_status = "isolated"
                    eth3_status = "isolated"
                    eth3_rx = 0.0
                    eth3_drop = 12480
                    temp_c = 24.0
                    power_kw = 4.2

            if rack_id == "Rack-A3" and scan_active:
                rack_status = "warning"
                badge = "Scan Target"
                hb_status = "normal"

            leaf = DeviceUnit(
                id=sw_id,
                name=f"Leaf Switch {sw_id}",
                role="leaf",
                u_start=40,
                u_height=1,
                status=sw_status,  # type: ignore[arg-type]
                cpu_pct=42.0 if sw_status != "normal" else 14.0,
                ports=[
                    PortInfo(id=f"{sw_id}-eth1", name=f"{sw_id}-eth1", status="down" if (spine_down and not spine_rerouted) else "up", rx_mbps=320.0, tx_mbps=310.0, connected_to="sp1"),
                    PortInfo(id=f"{sw_id}-eth2", name=f"{sw_id}-eth2", status="up", rx_mbps=540.0 if spine_rerouted else 310.0, tx_mbps=520.0 if spine_rerouted else 305.0, connected_to="sp2"),
                    PortInfo(id=f"{sw_id}-eth3", name=f"{sw_id}-eth3", status=eth3_status, rx_mbps=eth3_rx, tx_mbps=160.0 if eth3_status == "up" else 0.0, dropped_pkts=eth3_drop, connected_to=h_a[0]),  # type: ignore[arg-type]
                    PortInfo(id=f"{sw_id}-eth4", name=f"{sw_id}-eth4", status="up", rx_mbps=192.0, tx_mbps=188.0, connected_to=h_b[0]),
                ],
            )
            host_a = DeviceUnit(
                id=h_a[0],
                name=f"Host-{h_a[0][1:]} (18U)",
                role="host",
                u_start=18,
                u_height=2,
                ip=h_a[1],
                status=ha_status,  # type: ignore[arg-type]
                cpu_pct=92.0 if ha_status == "attack" else (4.0 if ha_status == "isolated" else 28.0),
            )
            host_b = DeviceUnit(
                id=h_b[0],
                name=f"Host-{h_b[0][1:]} (16U)",
                role="host",
                u_start=16,
                u_height=2,
                ip=h_b[1],
                status=hb_status,  # type: ignore[arg-type]
                cpu_pct=24.0,
            )
            return RackInfo(
                id=rack_id,
                label=rack_id,
                row="A",
                col=col,
                role="Leaf Compute Rack",
                status=rack_status,  # type: ignore[arg-type]
                badge=badge,
                power_kw=round(power_kw, 1),
                temp_c=round(temp_c, 1),
                devices=[leaf, host_a, host_b],
            )

        racks = [
            make_leaf_rack("Rack-A1", 1, "s1", ("h1", "10.0.1.1"), ("h2", "10.0.1.2")),
            make_leaf_rack("Rack-A2", 2, "s2", ("h3", "10.0.2.3"), ("h4", "10.0.2.4")),
            make_leaf_rack("Rack-A3", 3, "s3", ("h5", "10.0.3.5"), ("h6", "10.0.3.6")),
            make_leaf_rack("Rack-A4", 4, "s4", ("h7", "10.0.4.7"), ("h8", "10.0.4.8")),
            RackInfo(
                id="Rack-B1",
                label="Rack-B1",
                row="B",
                col=1,
                role="Spine-1 Core",
                status="down" if spine_down else "normal",
                badge="Link Down" if spine_down else "Spine-1",
                power_kw=2.1 if spine_down else 5.2,
                temp_c=21.2 if spine_down else 25.0,
                devices=[
                    DeviceUnit(
                        id="sp1",
                        name="Spine Switch sp1",
                        role="spine",
                        u_start=40,
                        u_height=2,
                        status="down" if spine_down else "normal",
                        cpu_pct=0.0 if spine_down else 22.0,
                        ports=[
                            PortInfo(id="sp1-eth1", name="sp1-eth1", status="down" if spine_down else "up", connected_to="s1"),
                            PortInfo(id="sp1-eth2", name="sp1-eth2", status="down" if spine_down else "up", connected_to="s2"),
                            PortInfo(id="sp1-eth3", name="sp1-eth3", status="down" if spine_down else "up", connected_to="s3"),
                            PortInfo(id="sp1-eth4", name="sp1-eth4", status="down" if spine_down else "up", connected_to="s4"),
                        ],
                    )
                ],
            ),
            RackInfo(
                id="Rack-B2",
                label="Rack-B2",
                row="B",
                col=2,
                role="Spine-2 Core",
                status="warning" if (spine_down and not spine_rerouted) else "normal",
                badge="Failover Active" if spine_rerouted else "Spine-2",
                power_kw=6.1 if spine_rerouted else 5.1,
                temp_c=26.4 if spine_rerouted else 24.8,
                devices=[
                    DeviceUnit(
                        id="sp2",
                        name="Spine Switch sp2",
                        role="spine",
                        u_start=40,
                        u_height=2,
                        status="warning" if (spine_down and not spine_rerouted) else "normal",
                        cpu_pct=58.0 if spine_rerouted else 21.0,
                        ports=[
                            PortInfo(id="sp2-eth1", name="sp2-eth1", status="up", rx_mbps=640.0 if spine_rerouted else 310.0, connected_to="s1"),
                            PortInfo(id="sp2-eth2", name="sp2-eth2", status="up", rx_mbps=690.0 if spine_rerouted else 320.0, connected_to="s2"),
                            PortInfo(id="sp2-eth3", name="sp2-eth3", status="up", rx_mbps=610.0 if spine_rerouted else 290.0, connected_to="s3"),
                            PortInfo(id="sp2-eth4", name="sp2-eth4", status="up", rx_mbps=590.0 if spine_rerouted else 285.0, connected_to="s4"),
                        ],
                    )
                ],
            ),
            RackInfo(
                id="Rack-B3",
                label="Rack-B3",
                row="B",
                col=3,
                role="Security Scrubber",
                status="warning" if ddos_mitigated else "normal",
                badge="Scrubbing" if ddos_mitigated else "Scrubber",
                power_kw=5.8 if ddos_mitigated else 3.4,
                temp_c=26.9 if ddos_mitigated else 22.8,
                devices=[
                    DeviceUnit(
                        id="scrubber1",
                        name="DDoS Scrubber Node",
                        role="scrubber",
                        u_start=24,
                        u_height=4,
                        ip="10.0.99.10",
                        status="warning" if ddos_mitigated else "normal",
                        cpu_pct=64.0 if ddos_mitigated else 8.0,
                        ports=[
                            PortInfo(id="scrub-eth0", name="scrub-eth0", status="up", rx_mbps=3600.0 if ddos_mitigated else 12.0, tx_mbps=140.0, connected_to="edge1"),
                        ],
                    )
                ],
            ),
            RackInfo(
                id="Rack-B4",
                label="Rack-B4",
                row="B",
                col=4,
                role="Edge Gateway",
                status="warning" if ddos_active else "normal",
                badge="DDoS Ingress" if ddos_active else "Edge",
                power_kw=4.9 if ddos_active else 3.9,
                temp_c=25.8 if ddos_active else 23.2,
                devices=[
                    DeviceUnit(
                        id="edge1",
                        name="Edge Gateway edge1",
                        role="edge",
                        u_start=40,
                        u_height=2,
                        ip="10.0.0.254",
                        status="warning" if ddos_active else "normal",
                        cpu_pct=78.0 if ddos_active else 19.0,
                        ports=[
                            PortInfo(id="edge1-eth1", name="edge1-eth1", status="up", rx_mbps=4200.0 if sc == "ddos" else 420.0, connected_to="sp1"),
                            PortInfo(id="edge1-eth2", name="edge1-eth2", status="up", rx_mbps=3600.0 if ddos_mitigated else 25.0, connected_to="scrubber1"),
                        ],
                    )
                ],
            ),
        ]
        return racks

    def _build_links(self) -> list[LinkInfo]:
        sc = self.active_scenario
        pol = self.policies
        ddos_active = sc == "ddos" and not pol.divert_scrubber
        ddos_mitigated = sc == "ddos" and pol.divert_scrubber
        scan_active = sc == "east_west_scan" and not pol.micro_segmentation
        spine_down = sc == "spine_failure"
        spine_rerouted = sc == "spine_failure" and pol.dynamic_reroute

        links: list[LinkInfo] = []
        for idx, leaf_rack in enumerate(["Rack-A1", "Rack-A2", "Rack-A3", "Rack-A4"], start=1):
            sp1_state = "down" if spine_down else ("attack" if (ddos_active and idx == 2) else "normal")
            links.append(
                LinkInfo(
                    id=f"sp1-s{idx}",
                    source_rack="Rack-B1",
                    target_rack=leaf_rack,
                    source_node="sp1",
                    target_node=f"s{idx}",
                    utilization_pct=0.0 if spine_down else (88.0 if sp1_state == "attack" else 18.0),
                    state=sp1_state,  # type: ignore[arg-type]
                    kind="spine_leaf",
                )
            )
            sp2_state = "warning" if (spine_down and not spine_rerouted) else ("normal" if not ddos_active or idx != 2 else "attack")
            links.append(
                LinkInfo(
                    id=f"sp2-s{idx}",
                    source_rack="Rack-B2",
                    target_rack=leaf_rack,
                    source_node="sp2",
                    target_node=f"s{idx}",
                    utilization_pct=46.0 if spine_rerouted else 16.0,
                    state=sp2_state,  # type: ignore[arg-type]
                    kind="spine_leaf",
                )
            )

        links.append(
            LinkInfo(
                id="edge-sp1",
                source_rack="Rack-B4",
                target_rack="Rack-B1",
                source_node="edge1",
                target_node="sp1",
                utilization_pct=0.0 if spine_down else (94.0 if ddos_active else 22.0),
                state="down" if spine_down else ("attack" if ddos_active else "normal"),
                kind="edge",
            )
        )
        links.append(
            LinkInfo(
                id="edge-scrubber",
                source_rack="Rack-B4",
                target_rack="Rack-B3",
                source_node="edge1",
                target_node="scrubber1",
                utilization_pct=78.0 if ddos_mitigated else 4.0,
                state="diverted" if ddos_mitigated else "normal",
                kind="scrubber",
            )
        )
        if scan_active:
            links.append(
                LinkInfo(
                    id="ew-a2-a3",
                    source_rack="Rack-A2",
                    target_rack="Rack-A3",
                    source_node="h3",
                    target_node="h5",
                    utilization_pct=72.0,
                    state="scan",
                    kind="east_west",
                )
            )
        return links

    def _build_flow_rules(self) -> list[FlowRule]:
        rules: list[FlowRule] = [
            FlowRule(
                switch_id="s2",
                table_id=0,
                priority=10,
                match="eth_type=0x0800, normal",
                actions="NORMAL (FORWARD)",
                packet_count=self._flow_pkt_base["base_fwd"],
                byte_count=self._flow_pkt_base["base_fwd"] * 1024,
                status="active",
                note="Baseline Leaf L2/L3 forwarding",
            ),
            FlowRule(
                switch_id="edge1",
                table_id=0,
                priority=10,
                match="ip, nw_dst=10.0.0.0/16",
                actions="OUTPUT:sp1,sp2",
                packet_count=self._flow_pkt_base["base_fwd"] // 2,
                byte_count=(self._flow_pkt_base["base_fwd"] // 2) * 960,
                status="active",
                note="North-South ingress forwarding",
            ),
        ]

        sc = self.active_scenario
        pol = self.policies

        if sc == "ddos" and pol.meter_limit_mbps < 1800:
            rules.insert(
                0,
                FlowRule(
                    switch_id="edge1",
                    table_id=0,
                    priority=150,
                    match="ip, ipv4_dst=10.0.2.3",
                    actions=f"METER:{int(pol.meter_limit_mbps)}Mbps, OUTPUT:sp1",
                    packet_count=self._flow_pkt_base["meter"],
                    byte_count=self._flow_pkt_base["meter"] * 512,
                    status="mitigation",
                    note="OpenFlow 1.3 Meter rate-limiting",
                ),
            )

        if sc == "ddos" and pol.divert_scrubber:
            rules.insert(
                0,
                FlowRule(
                    switch_id="edge1",
                    table_id=0,
                    priority=200,
                    match="tcp, ipv4_dst=10.0.2.3, tcp_flags=SYN",
                    actions="OUTPUT:scrubber1 (Rack-B3)",
                    packet_count=self._flow_pkt_base["scrubber"],
                    byte_count=self._flow_pkt_base["scrubber"] * 64,
                    status="mitigation",
                    note="DDoS traffic diverted to scrubber",
                ),
            )

        if sc == "east_west_scan" and pol.micro_segmentation:
            rules.insert(
                0,
                FlowRule(
                    switch_id="s2",
                    table_id=0,
                    priority=100,
                    match="in_port=3, ipv4_src=10.0.2.3",
                    actions="DROP",
                    packet_count=self._flow_pkt_base["micro_seg"],
                    byte_count=self._flow_pkt_base["micro_seg"] * 64,
                    status="mitigation",
                    note="Port-level micro-segmentation (h4 unaffected)",
                ),
            )

        if sc == "spine_failure" and pol.dynamic_reroute:
            rules.insert(
                0,
                FlowRule(
                    switch_id="s1..s4",
                    table_id=0,
                    priority=180,
                    match="ip, nw_dst=10.0.0.0/16",
                    actions="GROUP:ECMP_BACKUP -> OUTPUT:sp2",
                    packet_count=self._flow_pkt_base["reroute"],
                    byte_count=self._flow_pkt_base["reroute"] * 1024,
                    status="mitigation",
                    note="Dynamic failover via Spine-2",
                ),
            )
        return rules

    def _build_comparison(self, current: TelemetryPoint) -> ComparisonMetrics:
        sc = self.active_scenario
        pol = self.policies
        if sc == "ddos":
            return ComparisonMetrics(
                scenario_label="External DDoS Flood (Rack-B4 -> Rack-A2)",
                traditional_mttr_s=900.0,
                sdn_mttr_s=4.2,
                traditional_loss_pct=41.8,
                sdn_loss_pct=current.packet_loss_pct if pol.divert_scrubber else 18.5,
                traditional_latency_ms=82.0,
                sdn_latency_ms=current.latency_ms if pol.divert_scrubber else 24.0,
                same_rack_impact_pct=0.0,
                mitigated=pol.divert_scrubber,
            )
        if sc == "east_west_scan":
            return ComparisonMetrics(
                scenario_label="East-West Lateral Scan (Rack-A2 18U -> Rack-A3)",
                traditional_mttr_s=1200.0,
                sdn_mttr_s=1.8,
                traditional_loss_pct=14.2,
                sdn_loss_pct=current.packet_loss_pct if pol.micro_segmentation else 6.8,
                traditional_latency_ms=26.0,
                sdn_latency_ms=current.latency_ms if pol.micro_segmentation else 18.4,
                same_rack_impact_pct=0.0,
                mitigated=pol.micro_segmentation,
            )
        if sc == "spine_failure":
            return ComparisonMetrics(
                scenario_label="Core Spine-1 Uplink Failure",
                traditional_mttr_s=45.0,
                sdn_mttr_s=0.4,
                traditional_loss_pct=28.4,
                sdn_loss_pct=current.packet_loss_pct if pol.dynamic_reroute else 28.4,
                traditional_latency_ms=48.5,
                sdn_latency_ms=current.latency_ms if pol.dynamic_reroute else 48.5,
                same_rack_impact_pct=0.0,
                mitigated=pol.dynamic_reroute,
            )
        return ComparisonMetrics(
            scenario_label="Normal Baseline",
            traditional_mttr_s=900.0,
            sdn_mttr_s=4.2,
            traditional_loss_pct=41.8,
            sdn_loss_pct=0.02,
            traditional_latency_ms=82.0,
            sdn_latency_ms=2.2,
            same_rack_impact_pct=0.0,
            mitigated=True,
        )

    def get_snapshot(self) -> SystemSnapshot:
        current = self.telemetry_history[-1]
        return SystemSnapshot(
            engine_mode="simulator",
            mininet_connected=False,
            active_scenario=self.active_scenario,  # type: ignore[arg-type]
            view_mode=self.view_mode,  # type: ignore[arg-type]
            focused_rack=self.focused_rack,
            policies=self.policies,
            racks=self._build_racks(),
            links=self._build_links(),
            flow_rules=self._build_flow_rules(),
            telemetry_history=self.telemetry_history,
            current_metrics=current,
            comparison=self._build_comparison(current),
            event_logs=self.event_logs,
            lan_urls=self.lan_urls,
        )
