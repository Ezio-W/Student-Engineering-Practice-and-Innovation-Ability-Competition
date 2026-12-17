"""Live Mininet + OpenFlow 1.3 NetworkEngine adapter.

Polls the Ubuntu VM `vm_sdn_agent.py` over HTTP (:8090) in a background thread
so the 10 Hz WebSocket tick loop never blocks, and forwards commands live to OvS.
"""
from __future__ import annotations

import json
import os
import threading
import time
import urllib.request
from typing import Any

from ..protocol import Alert, Flow, StateData
from .base import CommandRejected, NetworkEngine
from .sim import SimEngine

DEFAULT_VM_URL = os.environ.get("MININET_AGENT_URL", "http://192.168.14.128:8090").rstrip("/")


class MininetEngine(NetworkEngine):
    name = "mininet"

    def __init__(self, agent_url: str = DEFAULT_VM_URL) -> None:
        self.agent_url = agent_url.rstrip("/")
        self._mirror = SimEngine()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._cached_tel: dict[str, Any] = {}
        self.connected = False

    def check_health(self) -> bool:
        try:
            with urllib.request.urlopen(f"{self.agent_url}/api/health", timeout=1.5) as r:
                data = json.loads(r.read().decode())
                self.connected = bool(data.get("ok"))
                return self.connected
        except Exception:
            self.connected = False
            return False

    @property
    def tick(self) -> int:
        return self._mirror.tick

    def start(self) -> None:
        self._mirror.start()
        self._stop_event.clear()
        if self._thread is None or not self._thread.is_alive():
            self._thread = threading.Thread(target=self._poll_loop, daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        self._mirror.stop()

    def _poll_loop(self) -> None:
        while not self._stop_event.is_set():
            try:
                with urllib.request.urlopen(f"{self.agent_url}/api/telemetry", timeout=1.5) as r:
                    data = json.loads(r.read().decode())
                with self._lock:
                    self._cached_tel = data
                    self.connected = True
            except Exception:
                self.connected = False
            time.sleep(0.25)

    def _send_vm_async(self, action: str, params: dict) -> None:
        def _run() -> None:
            try:
                req = urllib.request.Request(
                    f"{self.agent_url}/api/command",
                    data=json.dumps({"action": action, "params": params}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(req, timeout=2.0):
                    self.connected = True
            except Exception:
                self.connected = False

        threading.Thread(target=_run, daemon=True).start()

    def step(self, dt_s: float) -> None:
        before = self._mirror.policies.model_copy()
        self._mirror.step(dt_s)
        after = self._mirror.policies
        if after.auto_pilot:
            with self._lock:
                real_loss = float(self._cached_tel.get("h1_h3_loss_pct") or 0.0)
            if (
                self._mirror.attack.active
                and not after.scrub
                and not after.hybrid_guard
                and self._mirror._auto_ddos_elapsed >= 2.0
                and real_loss >= 30.0
            ):
                after.scrub = True
                after.meter_rate_gbps = None
                after.auto_decision_reason = (
                    f"[真机丢包越限触发] Mininet 实测丢包 {real_loss:.1f}% (Meter 无法压制) "
                    f"-> 自动牵引至低温清洗机柜 Rack-B3"
                )
            if after.meter_rate_gbps != before.meter_rate_gbps:
                self._send_vm_async("set_meter_rate", {"rate_gbps": after.meter_rate_gbps})
            if after.scrub != before.scrub:
                self._send_vm_async("mitigate_scrub", {"enabled": after.scrub})
            if after.hybrid_guard != before.hybrid_guard:
                self._send_vm_async("mitigate_hybrid", {"enabled": after.hybrid_guard})
            if after.isolate != before.isolate:
                self._send_vm_async("micro_isolate", {"enabled": after.isolate})
            if after.reroute != before.reroute:
                self._send_vm_async("enable_reroute", {"enabled": after.reroute})

    def snapshot(self) -> StateData:
        st = self._mirror.snapshot()
        st.engine = self.name
        with self._lock:
            tel = dict(self._cached_tel)
        if tel.get("ok"):
            # Overlay authentic Mininet measured RTT & packet loss on active scenario
            rtt = float(tel.get("h1_h3_rtt_ms") or st.fabric.avg_rtt_ms)
            loss = float(tel.get("h1_h3_loss_pct") or 0.0)
            if st.scan.active:
                # During scan/micro-isolation, report healthy control host (h4) business loss & RTT
                rtt4 = float(tel.get("h1_h4_rtt_ms") or st.fabric.avg_rtt_ms)
                loss4 = float(tel.get("h1_h4_loss_pct") or 0.0)
                st.fabric.avg_rtt_ms = round(rtt4 if rtt4 > 0 else st.fabric.avg_rtt_ms, 2)
                st.fabric.loss_pct = round(loss4, 2)
            elif st.attack.active or st.fabric.links_down > 0:
                st.fabric.avg_rtt_ms = round(rtt, 2)
                st.fabric.loss_pct = round(loss, 2)
            else:
                st.fabric.avg_rtt_ms = round(rtt if rtt > 0 else st.fabric.avg_rtt_ms, 2)
                st.fabric.loss_pct = round(loss, 2)
            if tel.get("flows"):
                st.fabric.flows_active = len(tel["flows"])
        return st

    def flows(self) -> list[Flow]:
        with self._lock:
            raw_flows = list(self._cached_tel.get("flows") or [])
        if not raw_flows:
            return self._mirror.flows()
        out: list[Flow] = []
        for f in raw_flows:
            out.append(
                Flow(
                    table=int(f.get("table", 0)),
                    priority=int(f.get("priority", 10)),
                    cookie=str(f.get("cookie", "0x10")),
                    match=dict(f.get("match") or {}),
                    actions=list(f.get("actions") or []),
                    packet_count=int(f.get("packet_count", 0)),
                    byte_count=int(f.get("byte_count", 0)),
                    duration_s=float(f.get("duration_s", 0.0)),
                    purpose=str(f.get("purpose", "")),
                )
            )
        return out

    def apply_command(self, action: str, params: dict) -> dict:
        detail = self._mirror.apply_command(action, params)
        if action == "set_rack_cooling":
            return detail
        try:
            req = urllib.request.Request(
                f"{self.agent_url}/api/command",
                data=json.dumps({"action": action, "params": params}).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=2.5) as r:
                vm_res = json.loads(r.read().decode())
                detail["vm"] = vm_res.get("detail", {})
                self.connected = True
            if action == "enable_reroute" and bool(params.get("enabled", True)):
                vm_ms = detail.get("vm", {}).get("failover_ms")
                if vm_ms is not None:
                    self._mirror.policies.last_failover_ms = float(vm_ms)
            if action == "inject_link_failure" and self._mirror.policies.auto_pilot:
                t0 = time.perf_counter()
                rr_req = urllib.request.Request(
                    f"{self.agent_url}/api/command",
                    data=json.dumps({"action": "enable_reroute", "params": {"enabled": True}}).encode("utf-8"),
                    headers={"Content-Type": "application/json"},
                    method="POST",
                )
                with urllib.request.urlopen(rr_req, timeout=2.5) as rr_resp:
                    rr_data = json.loads(rr_resp.read().decode())
                vm_ms = (rr_data.get("detail") or {}).get("failover_ms")
                failover_ms = float(vm_ms) if vm_ms is not None else round((time.perf_counter() - t0) * 1000.0, 1)
                t_b2 = self._mirror._rack_temp_out.get("B2", 32.2)
                self._mirror.policies.reroute = True
                self._mirror.policies.last_failover_ms = failover_ms
                self._mirror.policies.auto_decision_reason = (
                    f"[OpenFlow OFPGT_FF 毫秒级快切] Spine-1 断链已由 OVS 倒换至 Spine-2 "
                    f"(Rack-B2, {t_b2:.1f}°C) · OVS 实测耗时 {failover_ms:.1f} ms"
                )
        except Exception as e:
            self.connected = False
            raise CommandRejected("vm_unreachable", f"Mininet VM 连接失败: {e}") from e
        return detail

    def drain_alerts(self) -> list[Alert]:
        return self._mirror.drain_alerts()
