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
import hmac
import os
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

from defense_timing import measure_defense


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

H3_LINK_BASE_KBIT = 10000
H3_METER_MIN_KBIT = 8150
H3_METER_MAX_KBIT = 9750
METER_BIZ_RESERVE_KBIT = 7000
# Guardrails, not discrete rate tiers. The policy acts on measured ingress load.
HYBRID_BORDER_MAX_KBIT = 875
HYBRID_BORDER_MIN_KBIT = 250
HYBRID_BORDER_FALLBACK_KBIT = 500
HYBRID_BORDER_KNEE_MBPS = 60.0
UDP_BIZ_PORT = 5300
UDP_FLOOD_PORT = 5301
# This bounded benchmark reuses only the normal h1 → h3 business probe.
BUSINESS_TEST_RATES = (6.0, 7.5, 8.5, 9.5, 10.0)
BUSINESS_TEST_ROUNDS = 3
BUSINESS_TEST_TIMEOUT = 55
BUSINESS_LOSS_LIMIT_PCT = 6.0
BUSINESS_RTT_LIMIT_MS = 10.0


def hybrid_border_cap_kbps(offered_mbps: float) -> int:
    return round(max(HYBRID_BORDER_MIN_KBIT,
                     HYBRID_BORDER_MAX_KBIT / (1 + offered_mbps / HYBRID_BORDER_KNEE_MBPS)))


def local_meter_caps_kbps(offered_mbps: float | None) -> tuple[int, int]:
    """Continuous h3 egress cap and a per-Spine-port residual budget."""
    egress = H3_METER_MIN_KBIT
    if offered_mbps is not None:
        egress += round((H3_METER_MAX_KBIT - H3_METER_MIN_KBIT) / (1 + offered_mbps / 35.0))
    # Budget for both ingress ports even when only one carries traffic.
    return egress, (egress - METER_BIZ_RESERVE_KBIT) // 2

UDP_FLOOD_PY = r'''
import socket, sys, time
dst_ip, port, rate_mbps = sys.argv[1], int(sys.argv[2]), float(sys.argv[3])
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
payload = b"F" * 1400
interval = (1400 * 8.0) / (rate_mbps * 1e6)
t_next = time.perf_counter()
while True:
    sock.sendto(payload, (dst_ip, port))
    t_next += interval
    rem = t_next - time.perf_counter()
    if rem > 0.0005:
        time.sleep(rem)
'''

UDP_DRAIN_PY = r'''
import socket, sys
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("0.0.0.0", int(sys.argv[1])))
while True:
    sock.recvfrom(4096)
'''

UDP_BIZ_SERVER_PY = r'''
import json, os, socket, sys, time
out_path = sys.argv[1]
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind(("0.0.0.0", int(sys.argv[2])))
sock.settimeout(0.04)
runs = {}
order = []
dirty = False
def flush():
    global dirty
    if not dirty:
        return
    tmp = out_path + ".tmp"
    with open(tmp, "w") as f:
        json.dump({k: {"packets": len(runs[k]), "bytes": sum(runs[k].values())} for k in order}, f)
    os.replace(tmp, out_path)
    dirty = False
def get_run(rid):
    if rid not in runs:
        runs[rid] = {}
        order.append(rid)
        if len(order) > 16:
            runs.pop(order.pop(0), None)
    return runs[rid]
while True:
    try:
        data, _ = sock.recvfrom(2048)
    except socket.timeout:
        flush()
        continue
    if data.startswith(b"FIN:"):
        get_run(data[4:].decode("ascii", "ignore"))
        dirty = True
        flush()
        continue
    parts = data.split(b":", 2)
    if len(parts) < 2:
        continue
    rid = parts[0].decode("ascii", "ignore")
    try:
        seq = int(parts[1])
    except ValueError:
        continue
    get_run(rid).setdefault(seq, len(data))
    dirty = True
    if seq % 20 == 0:
        flush()
'''

UDP_BIZ_SENDER_PY = r'''
import json, socket, sys, time
dst_ip, port, rid, count, size, rate_mbps = sys.argv[1], int(sys.argv[2]), sys.argv[3], int(sys.argv[4]), int(sys.argv[5]), float(sys.argv[6])
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
interval = (size * 8.0) / (rate_mbps * 1e6)
t_start = t_next = time.perf_counter()
pad = b"x" * max(0, size - 48)
sent_bytes = 0
for i in range(count):
    msg = f"{rid}:{i}:".encode() + pad
    sent_bytes += sock.sendto(msg[:size], (dst_ip, port))
    t_next += interval
    rem = t_next - time.perf_counter()
    if rem > 0.0005:
        time.sleep(rem)
elapsed = time.perf_counter() - t_start
fin = f"FIN:{rid}".encode()
for _ in range(3):
    sock.sendto(fin, (dst_ip, port))
    time.sleep(0.01)
print(json.dumps({"packets": count, "bytes": sent_bytes, "elapsed": elapsed}))
'''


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
        self.hybrid_ingress_kbps = HYBRID_BORDER_FALLBACK_KBIT
        self._border_counter: tuple[float, tuple[int, int]] | None = None
        self._border_offered: tuple[float, float] | None = None
        self._border_last_change = 0.0
        self._local_meter_caps: tuple[int, int] | None = None
        self._shaping_readback: tuple[int, float, str, dict[str, float]] | None = None
        self._policer_counter: tuple[int, float, dict[tuple[str, int], int]] | None = None
        self._policer_drops: tuple[int, float, float] | None = None
        self._shaping_wakeup = threading.Event()
        self._scrub_rx: tuple[int, float, int] | None = None
        self._business_profile = "daily"
        self._business_revision = 0
        self._business_test: dict[str, Any] | None = None
        self._business_baseline: tuple[float, float] | None = None
        self._business_after: tuple[int, float] | None = None
        self._business_reading: tuple[int, float, float, float] | None = None
        self._business_status = "idle"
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
            "hybrid_guard": False,
            "isolate": False,
            "reroute": False,
        }

        # Display-only reading, independent of the complete probe batch.
        self._h1_h3_loss_fast: tuple[float, float, int, float] | None = None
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
        self._shaping_thread = threading.Thread(target=self._shaping_loop, daemon=True)
        self._shaping_thread.start()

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
            p = host.popen(["iperf3", "-s"])
            self.server_procs.append(p)
        for name in ["h3", "h4"]:
            host = self.net.get(name)
            p = host.popen(["python3", "-c", UDP_BIZ_SERVER_PY, f"/tmp/dcn_udp_rx_{name}.json", str(UDP_BIZ_PORT)])
            self.server_procs.append(p)
        for name in ["h3", "scrubber"]:
            host = self.net.get(name)
            p = host.popen(["python3", "-c", UDP_DRAIN_PY, str(UDP_FLOOD_PORT)])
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
        subprocess.run(["pkill", "-f", "dcn_udp_flood"], capture_output=True)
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

    def _measure_udp_business(
        self, src_host: str, dst_host: str, dst_ip: str, count: int = 200, rate_mbps: float = 4.8
    ) -> tuple[float | None, float | None, float | None]:
        run_id = f"{dst_host}_{int(time.monotonic() * 1000)}"
        try:
            result = json.loads(self._ns_run(
                src_host,
                ["python3", "-c", UDP_BIZ_SENDER_PY, dst_ip, str(UDP_BIZ_PORT), run_id, str(count), "1200", str(rate_mbps)],
                timeout=4.0,
            ))
            sent, elapsed = result["packets"], result["elapsed"]
            if sent != count or not 0 < elapsed <= 4:
                return None, None, None
            time.sleep(0.08)
            with open(f"/tmp/dcn_udp_rx_{dst_host}.json", "r", encoding="utf-8") as f:
                counts = json.load(f)
            sample = counts[run_id]
            recv, recv_bytes = sample["packets"], sample["bytes"]
            sent_bytes = result["bytes"]
            if not 0 <= recv <= sent or not 0 <= recv_bytes <= sent_bytes <= sent * 1200:
                return None, None, None
            return (round((sent - recv) / sent * 100.0, 2),
                    round(recv_bytes * 8 / elapsed / 1e6, 3),
                    round(sent_bytes * 8 / elapsed / 1e6, 3))
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            return None, None, None

    def _set_business_profile(self, profile: Any) -> dict[str, Any]:
        if profile == "cancel":
            profile = self._business_profile
        if profile not in ("daily", "peak", "capacity"):
            return {"applied": False, "reason": "invalid_profile"}
        if profile != "daily" and self.scan_active:
            return {"applied": False, "reason": "unsupported_scenario"}
        if profile == "peak" and (self._business_baseline is None or self._business_baseline[0] <= 6.0):
            return {"applied": False, "reason": "baseline_required"}
        if profile == "capacity":
            baseline = not (self.attack_active or self.scan_active or self.spine1_down
                            or any(self.policies.get(k) for k in ("scrub", "hybrid_guard", "isolate", "reroute"))
                            or self.policies["meter_rate_gbps"] is not None)
            metered = (self.attack_active and not self.scan_active and not self.spine1_down
                       and self._local_meter_caps is not None and not self.policies.get("scrub")
                       and not self.policies.get("hybrid_guard"))
            if not baseline and not (metered and self._business_baseline is not None):
                return {"applied": False, "reason": "baseline_or_meter_required"}
            self._business_test = {"epoch": self.policy_epoch, "baseline": baseline, "index": 0,
                                   "rounds": [], "best": None, "until": time.monotonic() + BUSINESS_TEST_TIMEOUT}
            self._business_after = None
            self._business_status = "running"
        else:
            self._business_test = None
            self._business_profile = profile
            self._business_status = "idle"
        self._business_revision += 1
        self._business_reading = None
        self._h1_h3_loss_fast = None
        return {"applied": True}

    def _current_business_test(self) -> dict[str, Any] | None:
        test = self._business_test
        if test and (test["epoch"] != self.policy_epoch or time.monotonic() >= test["until"]):
            self._business_status = "interrupted" if test["epoch"] != self.policy_epoch else "timeout"
            self._business_test = None
        return self._business_test

    def _record_business_round(self, test: dict, loss: float | None, rtt: float, goodput: float | None) -> None:
        if self._current_business_test() is not test:
            return
        if loss is None or goodput is None or rtt <= 0:
            self._business_status = "unavailable"
            self._business_test = None
            return
        rounds = test["rounds"]
        rounds.append((loss, rtt, goodput))
        if len(rounds) < BUSINESS_TEST_ROUNDS:
            return
        if all(loss <= BUSINESS_LOSS_LIMIT_PCT and rtt <= BUSINESS_RTT_LIMIT_MS for loss, rtt, _ in rounds):
            measured = sum(goodput for _, _, goodput in rounds) / BUSINESS_TEST_ROUNDS
            if test["best"] is None or measured > test["best"][1]:
                test["best"] = (BUSINESS_TEST_RATES[test["index"]], round(measured, 3))
        rounds.clear()
        test["index"] += 1
        if test["index"] < len(BUSINESS_TEST_RATES):
            return
        best = test["best"]
        if best is not None:
            if test["baseline"]:
                self._business_baseline = best
            else:
                self._business_after = (self.policy_epoch, best[1])
        self._business_test = None
        self._business_status = "done" if best else "no_pass"

    def _update_border_rate(self) -> None:
        """Measure border TX before the peer Spine interfaces police ingress."""
        with self.lock:
            if not self.attack_active:
                return
            observed_epoch = self.policy_epoch
        try:
            links = json.loads(self._ns_run("border", ["ip", "-j", "-s", "link", "show"], timeout=1))
            if not isinstance(links, list):
                return
            tx = {link["ifname"]: link["stats64"]["tx"]["bytes"] for link in links
                  if isinstance(link, dict) and link.get("ifname") in ("border-eth1", "border-eth2")}
            counts = (tx["border-eth1"], tx["border-eth2"])
            if any(type(n) is not int or n < 0 for n in counts):
                return
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            return
        now = time.monotonic()
        with self.lock:
            if observed_epoch != self.policy_epoch or not self.attack_active:
                return
            previous = self._border_counter
            self._border_counter = (now, counts)
            if previous is None:
                return
            prev_time, prev_counts = previous
            elapsed = now - prev_time
            if not .25 <= elapsed <= 10 or any(a < b for a, b in zip(counts, prev_counts)):
                self._border_offered = None
                return
            raw_mbps = (sum(counts) - sum(prev_counts)) * 8 / elapsed / 1e6
            last = self._border_offered
            smoothed = .4 * raw_mbps + .6 * last[1] if last and now - last[0] <= 10 else raw_mbps
            self._border_offered = (now, smoothed)
            if (not self.policies.get("hybrid_guard") and not self.policies.get("scrub")
                    and self.policies.get("meter_rate_gbps") is not None):
                target = local_meter_caps_kbps(smoothed)
                current = self._local_meter_caps
                if now - self._border_last_change < 3 or (current and abs(target[0] - current[0]) < 25):
                    return
                self._border_last_change = now
                self.policy_epoch += 2
                try:
                    self._apply_local_meter_caps(target)
                except (OSError, subprocess.SubprocessError):
                    pass
                return
            if not self.policies.get("hybrid_guard") or now - self._border_last_change < 5:
                return
            target = hybrid_border_cap_kbps(smoothed)
            current = self.hybrid_ingress_kbps
            # Ignore tiny fluctuations; relax slowly, but tighten immediately.
            if abs(target - current) < 25:
                return
            target = min(target, current + 75)
            self._border_last_change = now
            try:
                self._apply_hybrid_border_cap(target)
            except (OSError, subprocess.SubprocessError):
                return
            self.policy_epoch += 2

    def _apply_hybrid_border_cap(self, target: int) -> None:
        self._write_border_cap(target)
        self.hybrid_ingress_kbps = target

    def _write_border_cap(self, target: int) -> None:
        args = ["ovs-vsctl", "--timeout=1"]
        for iface in ("sp1-eth5", "sp2-eth5"):
            args.extend(["--", "set", "interface", iface, f"ingress_policing_rate={target}",
                         f"ingress_policing_burst={max(32, target // 10)}"])
        subprocess.run(args, check=True, capture_output=True, timeout=1.5)

    def _apply_local_meter_caps(self, target: tuple[int, int]) -> None:
        egress, ingress = target
        previous = self._local_meter_caps
        self._local_meter_caps = None
        if previous is not None and egress > previous[0]:
            self._set_h3_egress_rate(egress, checked=True)
            self._write_border_cap(ingress)
        else:
            self._write_border_cap(ingress)
            self._set_h3_egress_rate(egress, checked=True)
        self._local_meter_caps = target

    def _start_local_meter(self) -> None:
        sensed = self._border_offered
        now = time.monotonic()
        fresh = sensed is not None and now - sensed[0] <= 10
        self._apply_local_meter_caps(local_meter_caps_kbps(sensed[1] if fresh else None))
        self._border_last_change = now if fresh else now - 3

    def _shaping_loop(self) -> None:
        """Sample the ingress and publish port readback without waiting for probes."""
        while not self._stop_event.is_set():
            self._refresh_shaping_readback()
            self._update_border_rate()
            self._refresh_shaping_readback()
            self._sample_policer_drops()
            self._shaping_wakeup.wait(.5)
            self._shaping_wakeup.clear()

    def _refresh_shaping_readback(self) -> None:
        with self.lock:
            epoch = self.policy_epoch
            if not self.attack_active or self.policies.get("scrub"):
                return
            if self.policies.get("hybrid_guard"):
                kind = "hybrid"
            elif self.policies.get("meter_rate_gbps") is not None:
                kind = "meter"
            else:
                return
            previous = self._shaping_readback
            if previous and previous[0] == epoch and time.monotonic() - previous[1] < 2:
                return
        limits = self._read_hybrid_limits()
        with self.lock:
            if self.policy_epoch == epoch:
                self._shaping_readback = (epoch, time.monotonic(), kind, limits)

    def _sample_policer_drops(self) -> None:
        """Count drops at the ingress policer itself, not all interface drops."""
        with self.lock:
            epoch = self.policy_epoch
            reading = self._shaping_readback
            if not reading or reading[0] != epoch or "border_ingress_cap_mbps" not in reading[3]:
                return
        counts: dict[tuple[str, int], int] = {}
        try:
            for port in ("sp1-eth5", "sp2-eth5"):
                filters = json.loads(subprocess.check_output(
                    ["tc", "-j", "-s", "filter", "show", "dev", port, "ingress"],
                    text=True, timeout=.75))
                actions = [action for rule in filters for action in rule.get("options", {}).get("actions", [])
                           if action.get("kind") == "police"]
                if len(actions) != 1:
                    raise ValueError("policer not identified")
                action = actions[0]
                drops = action["stats"]["drops"]
                if type(drops) is not int or drops < 0:
                    raise ValueError("invalid drop counter")
                counts[(port, action["index"])] = drops
        except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.SubprocessError):
            counts.clear()
        now = time.monotonic()
        with self.lock:
            if self.policy_epoch != epoch:
                return
            old = self._policer_counter
            self._policer_counter = (epoch, now, counts) if counts else None
            self._policer_drops = None
            if (old and old[0] == epoch and counts.keys() == old[2].keys()
                    and 0 < now - old[1] <= 5 and all(n >= old[2][key] for key, n in counts.items())):
                pps = (sum(counts.values()) - sum(old[2].values())) / (now - old[1])
                self._policer_drops = (epoch, now, round(pps, 1))

    def _probe_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                with self.lock:
                    epoch_before = self.policy_epoch
                    revision = self._business_revision
                    test = self._current_business_test()
                    baseline = self._business_baseline
                    rate = (BUSINESS_TEST_RATES[test["index"]] if test else
                            max(6.0, baseline[0] * .9) if baseline and self._business_profile == "peak" else 6.0)
                loss3, goodput3, demand3 = self._measure_udp_business(
                    "h1", "h3", "10.0.2.3", count=round(rate * 625 / 6), rate_mbps=rate)
                loss_stamp = time.monotonic()
                with self.lock:
                    if self.policy_epoch != epoch_before or self._business_revision != revision:
                        continue
                    self._business_reading = (
                        (epoch_before, loss_stamp, demand3, goodput3)
                        if demand3 is not None and goodput3 is not None else None
                    )
                    self._h1_h3_loss_fast = (
                        (loss3, loss_stamp, epoch_before, goodput3)
                        if loss3 is not None and goodput3 is not None else None
                    )
                rtt3, _ = self._parse_ping("h1", "10.0.2.3", count=4)
                if test:
                    with self.lock:
                        if self._business_revision == revision:
                            self._record_business_round(test, loss3, rtt3, goodput3)
                if loss3 == 100.0:
                    rtt3 = 0.0
                if self.policy_epoch != epoch_before:
                    time.sleep(0.05)
                    continue
                loss4, goodput4, _ = self._measure_udp_business("h1", "h4", "10.0.2.4", count=150, rate_mbps=6.0)
                rtt4, _ = self._parse_ping("h1", "10.0.2.4", count=3)
                _, loss35 = self._parse_ping("h3", "10.0.3.5", count=5)
                if self.policy_epoch != epoch_before:
                    time.sleep(0.05)
                    continue
                flows = self._collect_flows()
                limits = {}
                if self.policies.get("scrub"):
                    scrub_rate = self._read_scrub_rx_mbps(epoch_before)
                    if scrub_rate is not None:
                        limits["scrub_rx_mbps"] = scrub_rate
                with self.lock:
                    if self.policy_epoch != epoch_before or self._business_revision != revision:
                        continue
                    self.telemetry = {
                        "ok": True,
                        "loss_metric": "udp_business_stream",
                        "sample_monotonic": time.monotonic(),
                        "sample_epoch": epoch_before,
                        "h1_h3_rtt_ms": rtt3,
                        "h1_h3_loss_pct": loss3,
                        "h1_h3_udp_batch_goodput_mbps": goodput3,
                        "h1_h4_rtt_ms": rtt4,
                        "h1_h4_loss_pct": loss4,
                        "h1_h4_udp_goodput_mbps": goodput4,
                        "h3_h5_loss_pct": loss35,
                        "attack": {
                            "active": self.attack_active,
                            "intensity_gbps": self.attack_intensity_gbps,
                        },
                        "scan": {"active": self.scan_active},
                        "spine1_down": self.spine1_down,
                        "policies": dict(self.policies),
                        "flows": flows,
                        **limits,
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
            self._set_border_policing(None)
            self._set_h3_egress_rate(H3_LINK_BASE_KBIT)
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

    def _read_scrub_rx_mbps(self, epoch: int) -> float | None:
        """Actual B3 receive rate across both interfaces, within one policy."""
        try:
            links = json.loads(self._ns_run("scrubber", ["ip", "-j", "-s", "link", "show"], timeout=1))
            counts = {link["ifname"]: link["stats64"]["rx"]["bytes"] for link in links
                      if link.get("ifname") in ("scrubber-eth1", "scrubber-eth2")}
            total = counts["scrubber-eth1"] + counts["scrubber-eth2"]
        except (OSError, ValueError, KeyError, TypeError, subprocess.SubprocessError):
            self._scrub_rx = None
            return None
        now = time.monotonic()
        previous = self._scrub_rx
        self._scrub_rx = (epoch, now, total)
        if previous is None or previous[0] != epoch or total < previous[2]:
            return None
        elapsed = now - previous[1]
        return round((total - previous[2]) * 8 / elapsed / 1e6, 3) if 0 < elapsed <= 10 else None

    def _read_hybrid_limits(self, *, read_ingress: bool = True) -> dict[str, float]:
        """Read back the enforced ceilings, not the requested settings."""
        limits: dict[str, float] = {}
        try:
            tc = subprocess.check_output(["tc", "class", "show", "dev", "s2-eth3"], text=True, timeout=1)
            match = re.search(r"^class htb 5:1\b[^\n]*?\bceil (\d+(?:\.\d+)?)([KMG]?)bit\b", tc, re.M)
            if match:
                limits["h3_egress_cap_mbps"] = float(match[1]) * {"": 1e-6, "K": 1e-3, "M": 1, "G": 1000}[match[2]]
                limits["h3_nominal_cap_mbps"] = H3_LINK_BASE_KBIT / 1000
        except (OSError, subprocess.SubprocessError):
            pass
        if not read_ingress:
            return limits
        try:
            raw = subprocess.check_output([
                "ovs-vsctl", "--timeout=1", "get", "Interface", "sp1-eth5", "ingress_policing_rate",
                "--", "get", "Interface", "sp2-eth5", "ingress_policing_rate",
            ], text=True, timeout=1.5)
            left, right = map(int, raw.split())
            if left == right and left > 0:
                limits["border_ingress_cap_mbps"] = left / 1000
        except (OSError, ValueError, subprocess.SubprocessError):
            pass
        return limits

    def _set_h3_egress_rate(self, kbit: int, *, checked: bool = False) -> None:
        """Shape downstream s2->h3 HTB class 5:1 on s2-eth3 while keeping TCLink child netem qdisc."""
        burst = "15k" if kbit >= H3_LINK_BASE_KBIT else "2k"
        subprocess.run(
            ["tc", "class", "change", "dev", "s2-eth3", "parent", "5:", "classid", "5:1", "htb",
             "rate", f"{kbit}kbit", "ceil", f"{kbit}kbit", "burst", burst, "cburst", burst],
            capture_output=True, check=checked, timeout=1.5 if checked else None,
        )

    def _set_border_policing(self, kbps: int | None, *, burst_kbit: int | None = None) -> None:
        """Apply or clear OVS ingress rate policing on border ports (sp1-eth5, sp2-eth5)."""
        for iface in ("sp1-eth5", "sp2-eth5"):
            if kbps is None:
                subprocess.run(["ovs-vsctl", "clear", "interface", iface, "ingress_policing_rate"], capture_output=True)
                subprocess.run(["ovs-vsctl", "clear", "interface", iface, "ingress_policing_burst"], capture_output=True)
            else:
                burst = burst_kbit if burst_kbit is not None else max(250, kbps // 2)
                subprocess.run(
                    ["ovs-vsctl", "set", "interface", iface, f"ingress_policing_rate={kbps}", f"ingress_policing_burst={burst}"],
                    capture_output=True,
                )

    def apply_command(self, action: str, params: dict[str, Any]) -> dict[str, Any]:
        with self.lock:
            if action == "set_business_profile":
                return self._set_business_profile(params.get("profile"))
            if action == "set_meter_rate" and "expected_epoch" in params and (
                params["expected_epoch"] != self.policy_epoch or not self.attack_active
                or self.policies.get("hybrid_guard") or self.policies.get("scrub")
            ):
                return {"applied": False}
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
                    self._shaping_wakeup.set()

    def _apply_command_inner(self, action: str, params: dict[str, Any]) -> dict[str, Any]:
        if True:
            if action == "reset":
                self._set_business_profile("daily")
                self._kill_active_traffic()
                was_down = self.spine1_down
                self.attack_active = False
                self._local_meter_caps = None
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
                self._set_border_policing(None)
                self._set_h3_egress_rate(H3_LINK_BASE_KBIT)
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
                self._border_counter = None
                self._border_offered = None
                self._local_meter_caps = None
                self.policies["meter_rate_gbps"] = None
                self.attack_intensity_gbps = gbps
                self.attack_active = True
                self.policies["scrub"] = False
                self.policies["hybrid_guard"] = False
                ovs_ofctl(["del-flows", "sp1", "cookie=0x3ed/-1"])
                ovs_ofctl(["del-flows", "sp2", "cookie=0x3ed/-1"])
                ovs_ofctl(["del-flows", "sp1", "cookie=0x3e9/-1"])
                ovs_ofctl(["del-flows", "sp2", "cookie=0x3e9/-1"])
                self._set_border_policing(None)
                self._set_h3_egress_rate(H3_LINK_BASE_KBIT)
                # Scale 1-20 Gbps UI intensity into 16-55 Mbps stateless UDP flood over 10M bottleneck
                flood_mbps = max(16, min(55, int(gbps * 4.0 + 4)))
                border = self.net.get("border")
                proc = border.popen(["python3", "-c", UDP_FLOOD_PY, "10.0.2.3", str(UDP_FLOOD_PORT), str(flood_mbps), "dcn_udp_flood"])
                self.active_procs.append(proc)
                return {"attack_mbps": flood_mbps, "target": "10.0.2.3"}

            if action == "set_meter_rate":
                rate = params.get("rate_gbps")
                self.policies["meter_rate_gbps"] = float(rate) if rate is not None else None
                if rate is None:
                    self._local_meter_caps = None
                    if not self.policies.get("hybrid_guard"):
                        self._set_border_policing(None)
                        self._set_h3_egress_rate(H3_LINK_BASE_KBIT)
                    ovs_ofctl(["del-flows", "s2", "cookie=0x3ea/-1"])
                    return {"meter": None}
                if not self.policies.get("hybrid_guard") and self._local_meter_caps is None:
                    self._start_local_meter()
                ovs_ofctl([
                    "add-flow", "s2",
                    f"cookie=0x3ea,priority=200,ip,nw_dst=10.0.2.3,actions=mod_dl_dst:00:00:00:00:02:03,output:3",
                ])
                if params.get("replace_scrub") is True and not self.policies.get("hybrid_guard"):
                    for sp in ("sp1", "sp2"):
                        ovs_ofctl(["del-flows", sp, "cookie=0x3e9/-1"])
                    self.policies["scrub"] = False
                return {"meter_kbit": self._local_meter_caps[0] if self._local_meter_caps else None}

            if action == "mitigate_scrub":
                enabled = bool(params.get("enabled", True))
                self.policies["scrub"] = enabled
                if enabled:
                    self.policies["hybrid_guard"] = False
                    self._local_meter_caps = None
                    self.policies["meter_rate_gbps"] = None
                    self._set_border_policing(None)
                    self._set_h3_egress_rate(H3_LINK_BASE_KBIT)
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
                if enabled:
                    # Remove any earlier local Meter cap. Hybrid only polices
                    # the upstream ingress; h3 keeps its nominal link rate.
                    self._set_h3_egress_rate(H3_LINK_BASE_KBIT, checked=True)
                self.policies["hybrid_guard"] = enabled
                if enabled:
                    self.policies["scrub"] = False
                    self._local_meter_caps = None
                    self.policies["meter_rate_gbps"] = None
                    ovs_ofctl(["del-flows", "sp1", "cookie=0x3e9/-1"])
                    ovs_ofctl(["del-flows", "sp2", "cookie=0x3e9/-1"])
                    sensed = self._border_offered
                    now = time.monotonic()
                    initial_kbps = (hybrid_border_cap_kbps(sensed[1]) if sensed and now - sensed[0] <= 10
                                    else HYBRID_BORDER_FALLBACK_KBIT)
                    self._apply_hybrid_border_cap(initial_kbps)
                    self._border_last_change = now if sensed and now - sensed[0] <= 10 else now - 5
                    for sp in ["sp1", "sp2"]:
                        ovs_ofctl([
                            "add-flow", sp,
                            f"cookie=0x3ed,priority=320,ip,nw_src={BORDER_IP},nw_dst=10.0.2.3,"
                            f"actions=output:2",
                        ])
                    ovs_ofctl([
                        "add-flow", "s2",
                        f"cookie=0x3ea,priority=200,ip,nw_dst=10.0.2.3,actions=mod_dl_dst:00:00:00:00:02:03,output:3",
                    ])
                else:
                    ovs_ofctl(["del-flows", "sp1", "cookie=0x3ed/-1"])
                    ovs_ofctl(["del-flows", "sp2", "cookie=0x3ed/-1"])
                    if self.policies["meter_rate_gbps"] is not None:
                        self._start_local_meter()
                    else:
                        self._set_border_policing(None)
                        self._set_h3_egress_rate(H3_LINK_BASE_KBIT)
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
                    data = dict(mgr.telemetry)
                    now = time.monotonic()
                    test = mgr._current_business_test()
                    base, after = mgr._business_baseline, mgr._business_after
                    business = {
                        "profile": "capacity" if test else mgr._business_profile,
                        "status": mgr._business_status,
                        "progress": test["index"] * BUSINESS_TEST_ROUNDS + len(test["rounds"]) if test else None,
                        "total_rounds": len(BUSINESS_TEST_RATES) * BUSINESS_TEST_ROUNDS if test else None,
                        "baseline_mbps": base[1] if base else None,
                        "peak_available": bool(base and base[0] > 6.0),
                        "after_mbps": after[1] if after and after[0] == mgr.policy_epoch else None,
                    }
                    reading = mgr._business_reading
                    if reading and reading[0] == mgr.policy_epoch and now - reading[1] < 5:
                        business.update(age_ms=(now - reading[1]) * 1000,
                                        offered_mbps=reading[2], received_mbps=reading[3])
                    data["business_load"] = business
                    fast = mgr._h1_h3_loss_fast
                    if fast is not None and fast[2] == mgr.policy_epoch:
                        loss, loss_stamp, _, goodput = fast
                        data["h1_h3_loss_fast_pct"] = loss
                        data["h1_h3_loss_fast_age_ms"] = (now - loss_stamp) * 1000
                        data["h1_h3_udp_goodput_mbps"] = goodput
                    stamp = data.pop("sample_monotonic", None)
                    epoch = data.pop("sample_epoch", None)
                    if epoch != mgr.policy_epoch:
                        for name in ("h3_egress_cap_mbps", "h3_nominal_cap_mbps", "border_ingress_cap_mbps", "scrub_rx_mbps"):
                            data.pop(name, None)
                    if stamp is not None and epoch == mgr.policy_epoch:
                        data["sample_age_ms"] = (now - stamp) * 1000
                        data["sample_id"] = stamp
                        data["sample_epoch"] = epoch
                    reading = mgr._shaping_readback
                    data["shaping_readback"] = None
                    if reading and reading[0] == mgr.policy_epoch and now - reading[1] <= 5:
                        _, read_at, kind, limits = reading
                        fields = dict(limits)
                        drops = mgr._policer_drops
                        if drops and drops[0] == mgr.policy_epoch and now - drops[1] <= 3:
                            fields["border_policer_drop_pps"] = drops[2]
                        sensed = mgr._border_offered
                        if sensed and now - sensed[0] <= 10:
                            fields["border_offered_mbps"] = round(sensed[1], 3)
                        data["shaping_readback"] = {"kind": kind, "age_ms": (now - read_at) * 1000, **fields}
                        # Keep legacy snapshot fields tied to a complete batch.
                        if stamp is not None and epoch == mgr.policy_epoch:
                            data.update(fields)
                    self._send_json(data)
                return
            self._send_json({"error": "not_found"}, 404)

        def do_POST(self) -> None:
            if self.path == "/api/defense-timing":
                key = os.environ.get("DEFENSE_TIMING_TOKEN")
                if not key or not hmac.compare_digest(
                    self.headers.get("X-Defense-Timing-Token", "").encode(), key.encode()
                ):
                    self._send_json({"status": "unsupported"}, 403)
                    return
                self._send_json(measure_defense())
                return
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
        mgr._stop_event.set()
        mgr._shaping_wakeup.set()
        mgr._shaping_thread.join(timeout=5)
        mgr._kill_active_traffic()
        for sp in mgr.server_procs:
            try:
                sp.terminate()
            except Exception:
                pass
        net.stop()


if __name__ == "__main__":
    main()
