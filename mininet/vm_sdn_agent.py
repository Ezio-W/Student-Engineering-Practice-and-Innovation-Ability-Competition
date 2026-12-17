#!/usr/bin/env python3
"""Zero-dependency real Mininet + OpenFlow 1.3 SDN Agent for Ubuntu 24.04 VM.

Runs:
- 2 Spine (sp1, sp2) + 4 Leaf (s1..s4) + 8 Hosts (h1..h8) + scrubber + border
- Proactive OpenFlow 1.3 L3/L2 forwarding via ovs-ofctl (zero external controller needed)
- Real iperf3 UDP flood, real OpenFlow 1.3 Meter/Redirect/DROP/Failover rules
- Real ping RTT/loss probes & ovs-ofctl dump-flows telemetry over HTTP :8090
"""
from __future__ import annotations

import json
import re
import subprocess
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from mininet.link import TCLink
from mininet.log import setLogLevel
from mininet.net import Mininet
from mininet.node import OVSSwitch
from mininet.topo import Topo


HOST_INFO = {
    "h1": ("s1", 3, "10.0.1.1", "00:00:00:00:01:01"),
    "h2": ("s1", 4, "10.0.1.2", "00:00:00:00:01:02"),
    "h3": ("s2", 3, "10.0.2.3", "00:00:00:00:02:03"),
    "h4": ("s2", 4, "10.0.2.4", "00:00:00:00:02:04"),
    "h5": ("s3", 3, "10.0.3.5", "00:00:00:00:03:05"),
    "h6": ("s3", 4, "10.0.3.6", "00:00:00:00:03:06"),
    "h7": ("s4", 3, "10.0.4.7", "00:00:00:00:04:07"),
    "h8": ("s4", 4, "10.0.4.8", "00:00:00:00:04:08"),
}
BORDER_IP = "10.0.252.1"
BORDER_MAC = "00:00:00:00:fc:01"
SCRUBBER_IP = "10.0.253.1"
SCRUBBER_MAC = "00:00:00:00:fd:01"


class LeafSpineDcTopo(Topo):
    def build(self) -> None:
        sp1 = self.addSwitch("sp1", dpid="0000000000000011", protocols="OpenFlow13", failMode="secure")
        sp2 = self.addSwitch("sp2", dpid="0000000000000012", protocols="OpenFlow13", failMode="secure")

        leafs = [
            self.addSwitch(f"s{i}", dpid=f"000000000000000{i}", protocols="OpenFlow13", failMode="secure")
            for i in range(1, 5)
        ]

        # Port 1 on each leaf -> sp1; Port 2 -> sp2
        # Port i (1..4) on sp1/sp2 -> s_i
        for idx, leaf in enumerate(leafs, start=1):
            self.addLink(leaf, sp1, port1=1, port2=idx, cls=TCLink, bw=50, delay="0.5ms", max_queue_size=120)
            self.addLink(leaf, sp2, port1=2, port2=idx, cls=TCLink, bw=50, delay="0.5ms", max_queue_size=120)

        border = self.addHost("border", ip=f"{BORDER_IP}/16", mac=BORDER_MAC)
        scrubber = self.addHost("scrubber", ip=f"{SCRUBBER_IP}/16", mac=SCRUBBER_MAC)

        # Port 5 on sp1/sp2 -> border; Port 6 on sp1/sp2 -> scrubber
        self.addLink(border, sp1, port1=1, port2=5, cls=TCLink, bw=50, delay="0.4ms", max_queue_size=120)
        self.addLink(border, sp2, port1=2, port2=5, cls=TCLink, bw=50, delay="0.4ms", max_queue_size=120)
        self.addLink(scrubber, sp1, port1=1, port2=6, cls=TCLink, bw=50, delay="0.4ms", max_queue_size=120)
        self.addLink(scrubber, sp2, port1=2, port2=6, cls=TCLink, bw=50, delay="0.4ms", max_queue_size=120)

        # Host access links: 10 Mbps + bounded queue so real UDP flood causes authentic tail-drop & RTT spike
        for hname, (leaf_name, leaf_port, ip, mac) in HOST_INFO.items():
            h = self.addHost(hname, ip=f"{ip}/16", mac=mac)
            self.addLink(h, leaf_name, port1=1, port2=leaf_port, cls=TCLink, bw=10, delay="0.3ms", max_queue_size=35)


def ovs_ofctl(args: list[str]) -> str:
    res = subprocess.run(
        ["ovs-ofctl", "-O", "OpenFlow13", *args],
        capture_output=True,
        text=True,
        timeout=3,
    )
    return res.stdout


class MininetSdnManager:
    def __init__(self, net: Mininet) -> None:
        self.net = net
        self.lock = threading.Lock()
        self.policy_epoch = 0
        self.active_procs: list[subprocess.Popen[Any]] = []
        self.server_procs: list[subprocess.Popen[Any]] = []

        # State flags
        self.attack_active = False
        self.attack_intensity_gbps = 8.0
        self.scan_active = False
        self.spine1_down = False
        self.policies = {
            "meter_rate_gbps": None,
            "scrub": False,
            "isolate": False,
            "reroute": False,
        }

        self.telemetry: dict[str, Any] = {
            "ok": True,
            "h1_h3_rtt_ms": 1.6,
            "h1_h3_loss_pct": 0.0,
            "h1_h4_rtt_ms": 1.6,
            "h1_h4_loss_pct": 0.0,
            "h3_h5_loss_pct": 0.0,
            "flows": [],
        }

        self._install_base_flows()
        self._start_background_servers()
        self._stop_event = threading.Event()
        self._probe_thread = threading.Thread(target=self._probe_loop, daemon=True)
        self._probe_thread.start()

    def _install_sp1_base_flows(self) -> None:
        ovs_ofctl(["del-flows", "sp1"])
        for leaf_idx in range(1, 5):
            ovs_ofctl([
                "add-flow", "sp1",
                f"cookie=0x10,priority=10,ip,nw_dst=10.0.{leaf_idx}.0/24,actions=output:{leaf_idx}",
            ])
        ovs_ofctl(["add-flow", "sp1", f"cookie=0x10,priority=10,ip,nw_dst={BORDER_IP},actions=output:5"])
        ovs_ofctl(["add-flow", "sp1", f"cookie=0x10,priority=10,ip,nw_dst={SCRUBBER_IP},actions=output:6"])

    def _install_base_flows(self) -> None:
        for sw in ["sp1", "sp2", "s1", "s2", "s3", "s4"]:
            ovs_ofctl(["del-flows", sw])

        # Spine switches: route by destination subnet / special host
        for sp in ["sp1", "sp2"]:
            for leaf_idx in range(1, 5):
                ovs_ofctl([
                    "add-flow", sp,
                    f"cookie=0x10,priority=10,ip,nw_dst=10.0.{leaf_idx}.0/24,actions=output:{leaf_idx}",
                ])
            ovs_ofctl(["add-flow", sp, f"cookie=0x10,priority=10,ip,nw_dst={BORDER_IP},actions=output:5"])
            ovs_ofctl(["add-flow", sp, f"cookie=0x10,priority=10,ip,nw_dst={SCRUBBER_IP},actions=output:6"])

        # Leaf switches: local hosts direct, remote hosts default -> sp1 (port 1)
        for leaf_idx in range(1, 5):
            sw = f"s{leaf_idx}"
            local_hosts = [(h, p, ip, mac) for h, (lname, p, ip, mac) in HOST_INFO.items() if lname == sw]
            for _, port, ip, mac in local_hosts:
                ovs_ofctl([
                    "add-flow", sw,
                    f"cookie=0x10,priority=20,ip,nw_dst={ip},actions=mod_dl_dst:{mac},output:{port}",
                ])
            ovs_ofctl(["add-flow", sw, "cookie=0x10,priority=10,ip,actions=output:1"])

    def _start_background_servers(self) -> None:
        for name in ["h3", "h4", "scrubber"]:
            host = self.net.get(name)
            p = host.popen(["iperf3", "-s", "-1", "-D"]) if False else host.popen(["iperf3", "-s"])
            self.server_procs.append(p)

    def _ns_run(self, host_name: str, cmd: list[str], timeout: float = 3.0) -> str:
        h = self.net.get(host_name)
        res = subprocess.run(
            ["mnexec", "-a", str(h.pid), *cmd],
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return res.stdout

    def _kill_active_traffic(self) -> None:
        for p in self.active_procs:
            try:
                p.terminate()
                p.wait(timeout=1)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass
        self.active_procs.clear()
        subprocess.run(["pkill", "-f", "iperf3 -c"], capture_output=True)
        subprocess.run(["pkill", "-f", "ping -i 0.05"], capture_output=True)

    def _parse_ping(self, host_name: str, dst_ip: str, count: int = 10) -> tuple[float, float]:
        out = self._ns_run(
            host_name,
            ["ping", "-c", str(count), "-i", "0.05", "-W", "1", dst_ip],
            timeout=5.0,
        )
        loss = 100.0
        rtt = 0.0
        m_loss = re.search(r"(\d+(?:\.\d+)?)%\s+packet loss", out)
        if m_loss:
            loss = float(m_loss.group(1))
        m_rtt = re.search(r"rtt min/avg/max/mdev = [\d.]+/([\d.]+)/", out)
        if m_rtt:
            rtt = float(m_rtt.group(1))
        return round(rtt, 2), round(loss, 1)

    def _collect_flows(self) -> list[dict[str, Any]]:
        flows: list[dict[str, Any]] = []
        purpose_map = {
            "0x3ed": "防热乒乓协同降载：核心层上游削峰 (prio=320)",
            "0x3e9": "DDoS 牵引至 Rack-B3 清洗机柜 (OpenFlow 1.3)",
            "0x3ea": "OpenFlow Meter 限速规则",
            "0x3eb": "端口级微隔离：DROP 10.0.2.3 (s2-eth3)",
            "0x3ec": "Spine-1 故障后 ECMP 动态重路由 -> Spine-2",
            "0x10": "Leaf-Spine 基础转发流表",
        }
        seen_base: set[tuple[str, str]] = set()
        base_count = 0
        for sw in ["s2", "sp1", "s1"]:
            raw = ovs_ofctl(["dump-flows", sw])
            for line in raw.splitlines():
                if "cookie=" not in line:
                    continue
                c_m = re.search(r"cookie=(0x[0-9a-fA-F]+)", line)
                p_m = re.search(r"priority=(\d+)", line)
                pk_m = re.search(r"n_packets=(\d+)", line)
                by_m = re.search(r"n_bytes=(\d+)", line)
                du_m = re.search(r"duration=([\d.]+)s", line)
                ac_m = re.search(r"actions=(.+)$", line)
                if not c_m or not ac_m:
                    continue
                cookie = c_m.group(1)
                prio = int(p_m.group(1)) if p_m else 10
                match_raw = line.split(" priority=")[-1].split(" actions=")[0]
                if cookie == "0x10":
                    if sw == "s1":
                        continue
                    key = (sw, match_raw)
                    if key in seen_base or base_count >= 6:
                        continue
                    seen_base.add(key)
                    base_count += 1
                    if sw == "s2" and "10.0.2.3" in match_raw:
                        purpose = "基础业务转发 (s2 → host3 18U)"
                    elif sw == "s2" and "10.0.2.4" in match_raw:
                        purpose = "基础业务转发 (s2 → host4 30U 对照机)"
                    elif sw == "s2" and prio == 10:
                        purpose = "基础跨机柜上联 (s2 → Spine-1)"
                    else:
                        purpose = "基础骨干转发 (sp1 子网路由)"
                else:
                    purpose = purpose_map.get(cookie, f"OpenFlow 1.3 ({sw})")
                pkts = int(pk_m.group(1)) if pk_m else 0
                byt = int(by_m.group(1)) if by_m else 0
                dur = float(du_m.group(1)) if du_m else 0.0
                act_str = ac_m.group(1).strip()
                actions = [{"drop": True}] if act_str == "drop" else [{"output": f"{sw}: {act_str}"}]
                flows.append({
                    "table": 0,
                    "priority": prio,
                    "cookie": cookie,
                    "match": {"switch": sw, "raw": match_raw},
                    "actions": actions,
                    "packet_count": pkts,
                    "byte_count": byt,
                    "duration_s": dur,
                    "purpose": purpose,
                })
        flows.sort(key=lambda f: (f["priority"], 1 if f["cookie"] != "0x10" else 0), reverse=True)
        return flows

    def _probe_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                epoch_before = self.policy_epoch
                rtt3, loss3 = self._parse_ping("h1", "10.0.2.3", count=10)
                if self.policy_epoch != epoch_before:
                    time.sleep(0.05)
                    continue
                rtt4, loss4 = self._parse_ping("h1", "10.0.2.4", count=5)
                _, loss35 = self._parse_ping("h3", "10.0.3.5", count=5)
                if self.policy_epoch != epoch_before:
                    time.sleep(0.05)
                    continue
                flows = self._collect_flows()
                with self.lock:
                    if self.policy_epoch != epoch_before:
                        continue
                    self.telemetry = {
                        "ok": True,
                        "h1_h3_rtt_ms": rtt3,
                        "h1_h3_loss_pct": loss3,
                        "h1_h4_rtt_ms": rtt4,
                        "h1_h4_loss_pct": loss4,
                        "h3_h5_loss_pct": loss35,
                        "attack": {
                            "active": self.attack_active,
                            "intensity_gbps": self.attack_intensity_gbps,
                        },
                        "scan": {"active": self.scan_active},
                        "spine1_down": self.spine1_down,
                        "policies": dict(self.policies),
                        "flows": flows,
                    }
            except Exception:
                pass
            time.sleep(0.3)

    def _clear_other_faults(self, keep: str) -> None:
        if keep != "ddos":
            self.attack_active = False
            self.policies["scrub"] = False
            self.policies["hybrid_guard"] = False
            self.policies["meter_rate_gbps"] = None
            ovs_ofctl(["del-flows", "sp1", "cookie=0x3ed/-1"])
            ovs_ofctl(["del-flows", "sp2", "cookie=0x3ed/-1"])
            ovs_ofctl(["del-flows", "sp1", "cookie=0x3e9/-1"])
            ovs_ofctl(["del-flows", "sp2", "cookie=0x3e9/-1"])
            ovs_ofctl(["del-flows", "s2", "cookie=0x3ea/-1"])
            subprocess.run(["ovs-vsctl", "clear", "interface", "s2-eth3", "ingress_policing_rate"], capture_output=True)
        if keep != "scan":
            self.scan_active = False
            self.policies["isolate"] = False
            ovs_ofctl(["del-flows", "s2", "cookie=0x3eb/-1"])
        if keep != "spine":
            if self.spine1_down or self.policies["reroute"]:
                was_down = self.spine1_down
                self.spine1_down = False
                self.policies["reroute"] = False
                if was_down:
                    for p in range(1, 7):
                        ovs_ofctl(["mod-port", "sp1", str(p), "up"])
                    self._install_sp1_base_flows()
                for leaf_idx in range(1, 5):
                    ovs_ofctl(["del-flows", f"s{leaf_idx}", "cookie=0x3ec/-1"])

    def _set_border_policing(self, kbps: int | None) -> None:
        """Apply or clear OVS ingress rate policing on border ports (sp1-eth5, sp2-eth5)."""
        for iface in ("sp1-eth5", "sp2-eth5"):
            if kbps is None:
                subprocess.run(["ovs-vsctl", "clear", "interface", iface, "ingress_policing_rate"], capture_output=True)
                subprocess.run(["ovs-vsctl", "clear", "interface", iface, "ingress_policing_burst"], capture_output=True)
            else:
                burst = max(250, kbps // 2)
                subprocess.run(
                    ["ovs-vsctl", "set", "interface", iface, f"ingress_policing_rate={kbps}", f"ingress_policing_burst={burst}"],
                    capture_output=True,
                )

    def apply_command(self, action: str, params: dict[str, Any]) -> dict[str, Any]:
        with self.lock:
            is_mutating = action in (
                "reset",
                "inject_ddos",
                "set_meter_rate",
                "mitigate_scrub",
                "mitigate_hybrid",
                "inject_scan",
                "micro_isolate",
                "inject_link_failure",
                "enable_reroute",
            )
            if is_mutating:
                self.policy_epoch += 1
            try:
                return self._apply_command_inner(action, params)
            finally:
                if is_mutating:
                    self.policy_epoch += 1

    def _apply_command_inner(self, action: str, params: dict[str, Any]) -> dict[str, Any]:
        if True:
            if action == "reset":
                self._kill_active_traffic()
                was_down = self.spine1_down
                self.attack_active = False
                self.scan_active = False
                self.spine1_down = False
                self.policies = {"meter_rate_gbps": None, "scrub": False, "hybrid_guard": False, "isolate": False, "reroute": False}
                ovs_ofctl(["del-flows", "sp1", "cookie=0x3ed/-1"])
                ovs_ofctl(["del-flows", "sp2", "cookie=0x3ed/-1"])
                ovs_ofctl(["del-flows", "sp1", "cookie=0x3e9/-1"])
                ovs_ofctl(["del-flows", "sp2", "cookie=0x3e9/-1"])
                self._set_border_policing(None)
                ovs_ofctl(["del-flows", "s2", "cookie=0x3ea/-1"])
                ovs_ofctl(["del-flows", "s2", "cookie=0x3eb/-1"])
                for leaf_idx in range(1, 5):
                    ovs_ofctl(["del-flows", f"s{leaf_idx}", "cookie=0x3ec/-1"])
                subprocess.run(["ovs-vsctl", "clear", "interface", "s2-eth3", "ingress_policing_rate"], capture_output=True)
                self._set_border_policing(None)
                if was_down:
                    for p in range(1, 7):
                        ovs_ofctl(["mod-port", "sp1", str(p), "up"])
                    self._install_sp1_base_flows()
                self.telemetry["h1_h3_loss_pct"] = 0.0
                self.telemetry["h1_h4_loss_pct"] = 0.0
                self.telemetry["h3_h5_loss_pct"] = 0.0
                self.telemetry["attack"] = {"active": False, "intensity_gbps": self.attack_intensity_gbps}
                self.telemetry["scan"] = {"active": False}
                self.telemetry["spine1_down"] = False
                self.telemetry["policies"] = dict(self.policies)
                return {"reset": True}

            if action == "inject_ddos":
                self._kill_active_traffic()
                self._clear_other_faults("ddos")
                gbps = float(params.get("intensity_gbps", 8.0))
                self.attack_intensity_gbps = gbps
                self.attack_active = True
                self.policies["scrub"] = False
                self.policies["hybrid_guard"] = False
                ovs_ofctl(["del-flows", "sp1", "cookie=0x3ed/-1"])
                ovs_ofctl(["del-flows", "sp2", "cookie=0x3ed/-1"])
                ovs_ofctl(["del-flows", "sp1", "cookie=0x3e9/-1"])
                ovs_ofctl(["del-flows", "sp2", "cookie=0x3e9/-1"])
                self._set_border_policing(None)
                # Scale 1-20 Gbps UI intensity into 12-55 Mbps real Mininet UDP flood over 10M bottleneck
                flood_mbps = max(12, min(55, int(gbps * 3.5)))
                border = self.net.get("border")
                proc = border.popen(["iperf3", "-c", "10.0.2.3", "-u", "-b", f"{flood_mbps}M", "-t", "180"])
                self.active_procs.append(proc)
                return {"attack_mbps": flood_mbps, "target": "10.0.2.3"}

            if action == "set_meter_rate":
                rate = params.get("rate_gbps")
                self.policies["meter_rate_gbps"] = float(rate) if rate is not None else None
                if rate is None:
                    subprocess.run(["ovs-vsctl", "clear", "interface", "s2-eth3", "ingress_policing_rate"], capture_output=True)
                    if not self.policies.get("hybrid_guard"):
                        self._set_border_policing(None)
                    ovs_ofctl(["del-flows", "s2", "cookie=0x3ea/-1"])
                    return {"meter": None}
                # Enforce rate policing on s2-eth3 + upstream border ingress so DDoS flood is genuinely throttled
                kbps = max(1200, int(float(rate) * 1000))
                subprocess.run(
                    ["ovs-vsctl", "set", "interface", "s2-eth3", f"ingress_policing_rate={kbps}", f"ingress_policing_burst={kbps // 2}"],
                    capture_output=True,
                )
                if not self.policies.get("hybrid_guard"):
                    self._set_border_policing(kbps)
                ovs_ofctl([
                    "add-flow", "s2",
                    f"cookie=0x3ea,priority=200,ip,nw_dst=10.0.2.3,actions=mod_dl_dst:00:00:00:00:02:03,output:3",
                ])
                return {"meter_kbps": kbps}

            if action == "mitigate_scrub":
                enabled = bool(params.get("enabled", True))
                self.policies["scrub"] = enabled
                if enabled:
                    self.policies["hybrid_guard"] = False
                    self._set_border_policing(None)
                    ovs_ofctl(["del-flows", "sp1", "cookie=0x3ed/-1"])
                    ovs_ofctl(["del-flows", "sp2", "cookie=0x3ed/-1"])
                    for sp in ["sp1", "sp2"]:
                        ovs_ofctl([
                            "add-flow", sp,
                            f"cookie=0x3e9,priority=300,ip,nw_src={BORDER_IP},nw_dst=10.0.2.3,"
                            f"actions=mod_dl_dst:{SCRUBBER_MAC},mod_nw_dst:{SCRUBBER_IP},output:6",
                        ])
                else:
                    ovs_ofctl(["del-flows", "sp1", "cookie=0x3e9/-1"])
                    ovs_ofctl(["del-flows", "sp2", "cookie=0x3e9/-1"])
                return {"scrub": enabled}

            if action == "mitigate_hybrid":
                enabled = bool(params.get("enabled", True))
                self.policies["hybrid_guard"] = enabled
                if enabled:
                    self.policies["scrub"] = False
                    ovs_ofctl(["del-flows", "sp1", "cookie=0x3e9/-1"])
                    ovs_ofctl(["del-flows", "sp2", "cookie=0x3e9/-1"])
                    self._set_border_policing(2500)
                    for sp in ["sp1", "sp2"]:
                        ovs_ofctl([
                            "add-flow", sp,
                            f"cookie=0x3ed,priority=320,ip,nw_src={BORDER_IP},nw_dst=10.0.2.3,"
                            f"actions=output:2",
                        ])
                else:
                    ovs_ofctl(["del-flows", "sp1", "cookie=0x3ed/-1"])
                    ovs_ofctl(["del-flows", "sp2", "cookie=0x3ed/-1"])
                    if self.policies["meter_rate_gbps"] is None:
                        self._set_border_policing(None)
                return {"hybrid_guard": enabled}

            if action == "inject_scan":
                self._kill_active_traffic()
                self._clear_other_faults("scan")
                self.scan_active = True
                self.policies["isolate"] = False
                ovs_ofctl(["del-flows", "s2", "cookie=0x3eb/-1"])
                h3 = self.net.get("h3")
                proc = h3.popen(["ping", "-i", "0.05", "10.0.3.5"])
                self.active_procs.append(proc)
                return {"scan": True, "src": "10.0.2.3"}

            if action == "micro_isolate":
                enabled = bool(params.get("enabled", True))
                self.policies["isolate"] = enabled
                if enabled:
                    ovs_ofctl([
                        "add-flow", "s2",
                        "cookie=0x3eb,priority=400,in_port=3,ip,nw_src=10.0.2.3,actions=drop",
                    ])
                else:
                    ovs_ofctl(["del-flows", "s2", "cookie=0x3eb/-1"])
                return {"isolate": enabled}

            if action == "inject_link_failure":
                self._kill_active_traffic()
                self._clear_other_faults("spine")
                self.spine1_down = True
                self.policies["reroute"] = False
                ovs_ofctl(["del-flows", "sp1"])
                for p in range(1, 7):
                    ovs_ofctl(["mod-port", "sp1", str(p), "down"])
                return {"spine1_down": True}

            if action == "enable_reroute":
                enabled = bool(params.get("enabled", True))
                self.policies["reroute"] = enabled
                t0 = time.perf_counter()
                for leaf_idx in range(1, 5):
                    sw = f"s{leaf_idx}"
                    if enabled:
                        # priority=15: higher than default uplink (10), lower than local host delivery (20)
                        ovs_ofctl(["add-flow", sw, "cookie=0x3ec,priority=15,ip,actions=output:2"])
                    else:
                        ovs_ofctl(["del-flows", sw, "cookie=0x3ec/-1"])
                failover_ms = round((time.perf_counter() - t0) * 1000.0, 1) if enabled else None
                return {"reroute": enabled, "failover_ms": failover_ms}

            return {"ignored": action}


def make_handler(mgr: MininetSdnManager):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def _send_json(self, data: dict[str, Any], code: int = 200) -> None:
            body = json.dumps(data, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self) -> None:
            if self.path == "/api/health":
                self._send_json({"ok": True, "engine": "mininet", "switches": ["sp1", "sp2", "s1", "s2", "s3", "s4"]})
                return
            if self.path == "/api/telemetry":
                with mgr.lock:
                    self._send_json(mgr.telemetry)
                return
            self._send_json({"error": "not_found"}, 404)

        def do_POST(self) -> None:
            if self.path == "/api/command":
                length = int(self.headers.get("Content-Length", "0"))
                raw = self.rfile.read(length) if length > 0 else b"{}"
                payload = json.loads(raw.decode("utf-8"))
                res = mgr.apply_command(str(payload.get("action", "")), payload.get("params") or {})
                self._send_json({"ok": True, "detail": res})
                return
            self._send_json({"error": "not_found"}, 404)

    return Handler


def main() -> None:
    setLogLevel("info")
    topo = LeafSpineDcTopo()
    net = Mininet(topo=topo, switch=OVSSwitch, controller=None, link=TCLink, autoSetMacs=False)
    net.start()
    net.staticArp()
    mgr = MininetSdnManager(net)
    server = ThreadingHTTPServer(("0.0.0.0", 8090), make_handler(mgr))
    print("[vm_sdn_agent] Mininet + OpenFlow 1.3 Agent listening on 0.0.0.0:8090", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        mgr._kill_active_traffic()
        net.stop()


if __name__ == "__main__":
    main()
