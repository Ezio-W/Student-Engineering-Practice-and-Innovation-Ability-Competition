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

from pydantic import ValidationError

from ..protocol import Alert, BusinessLoad, Flow, StateData
from .base import CommandRejected, NetworkEngine
from .sim import SimEngine

DEFAULT_VM_URL = os.environ.get("MININET_AGENT_URL", "http://192.168.14.128:8090").rstrip("/")
FAST_LOSS_MAX_AGE_MS = 10_000


class MininetEngine(NetworkEngine):
    name = "mininet"

    def __init__(self, agent_url: str = DEFAULT_VM_URL) -> None:
        self.agent_url = agent_url.rstrip("/")
        self._mirror = SimEngine()
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._cached_tel: dict[str, Any] = {}
        self._cached_at = 0.0
        self._next_meter_reconcile_at = 0.0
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
                    self._cached_at = time.monotonic()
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
            # Follow the shared thermal decision. A cached VM ping sample can
            # predate the Meter update and must not override it to force B3.
            if after.hybrid_guard and not before.hybrid_guard:
                # The VM's hybrid operation replaces diversion and applies the
                # local guard. Do not race it with independent Meter changes.
                self._send_vm_async("mitigate_hybrid", {"enabled": True})
            elif before.scrub and not after.scrub and after.meter_rate_gbps is not None:
                self._send_vm_async("set_meter_rate", {"rate_gbps": after.meter_rate_gbps, "replace_scrub": True})
            else:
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
            if after.meter_rate_gbps == before.meter_rate_gbps:
                self._reconcile_local_meter()

    def _reconcile_local_meter(self) -> None:
        """Retry a selected Meter if the active VM scenario has not applied it."""
        policies = self._mirror.policies
        attack = self._mirror.attack
        now = time.monotonic()
        if (not attack.active or policies.meter_rate_gbps is None or policies.scrub
                or policies.hybrid_guard or now < self._next_meter_reconcile_at):
            return
        with self._lock:
            tel, cache_age = dict(self._cached_tel), now - self._cached_at
        vm_attack, vm_policy = tel.get("attack") or {}, tel.get("policies") or {}
        epoch, age = tel.get("sample_epoch"), tel.get("sample_age_ms")
        if (type(epoch) is not int or type(age) not in (int, float) or not 0 <= age + cache_age * 1000 <= 5000
                or not vm_attack.get("active") or vm_attack.get("intensity_gbps") != attack.intensity_gbps
                or vm_policy.get("hybrid_guard") or vm_policy.get("scrub")):
            return
        if vm_policy.get("meter_rate_gbps") is not None and tel.get("h3_egress_cap_mbps") is not None:
            return
        self._next_meter_reconcile_at = now + 3
        self._send_vm_async("set_meter_rate", {"rate_gbps": policies.meter_rate_gbps, "expected_epoch": epoch})

    def snapshot(self) -> StateData:
        st = self._mirror.snapshot()
        st.engine = self.name
        with self._lock:
            tel = dict(self._cached_tel)
            cache_age_ms = (time.monotonic() - self._cached_at) * 1000
        if tel.get("ok"):
            load = tel.get("business_load")
            if isinstance(load, dict) and cache_age_ms <= 5000:
                load = dict(load)
                age = load.get("age_ms")
                if type(age) not in (float, int) or not 0 <= age + cache_age_ms <= 5000:
                    load.pop("offered_mbps", None)
                    load.pop("received_mbps", None)
                try:
                    st.fabric.business_load = BusinessLoad.model_validate(load)
                except ValidationError:
                    pass
            sample_age = tel.get("sample_age_ms")
            caps = None
            fast_caps = tel.get("shaping_readback")
            expected_kind = "hybrid" if st.policies.hybrid_guard else (
                "meter" if st.policies.meter_rate_gbps is not None and not st.policies.scrub else None)
            if isinstance(fast_caps, dict):
                age = fast_caps.get("age_ms")
                if (expected_kind is not None and fast_caps.get("kind") == expected_kind
                        and type(age) in (float, int) and 0 <= age and age + cache_age_ms <= 5000):
                    caps = fast_caps
            vm_policies = tel.get("policies") or {}
            matching_limiter = (st.policies.hybrid_guard and vm_policies.get("hybrid_guard")) or (
                st.policies.meter_rate_gbps is not None and not st.policies.scrub and not st.policies.hybrid_guard
                and vm_policies.get("meter_rate_gbps") is not None and not vm_policies.get("hybrid_guard")
                and not vm_policies.get("scrub"))
            if (type(sample_age) in (float, int)
                    and 0 <= sample_age and sample_age + cache_age_ms <= FAST_LOSS_MAX_AGE_MS):
                if "shaping_readback" not in tel and matching_limiter:
                    caps = tel
                scrub_rx = tel.get("scrub_rx_mbps")
                if st.policies.scrub and type(scrub_rx) in (float, int) and 0 <= scrub_rx < float("inf"):
                    st.fabric.scrub_rx_mbps = float(scrub_rx)
            if caps is not None:
                for field in ("h3_egress_cap_mbps", "h3_nominal_cap_mbps", "border_ingress_cap_mbps"):
                    value = caps.get(field)
                    if type(value) in (float, int) and 0 < value < float("inf"):
                        setattr(st.fabric, field, float(value))
                offered = caps.get("border_offered_mbps")
                if type(offered) in (float, int) and 0 <= offered < float("inf"):
                    st.fabric.border_offered_mbps = float(offered)
                drops = caps.get("border_policer_drop_pps")
                if type(drops) in (float, int) and 0 <= drops < float("inf"):
                    st.fabric.border_policer_drop_pps = float(drops)
            # Overlay authentic Mininet measured RTT & packet loss on active scenario
            rtt = float(tel.get("h1_h3_rtt_ms") or st.fabric.avg_rtt_ms)
            loss = float(tel.get("h1_h3_loss_pct") or 0.0)
            fast_loss = tel.get("h1_h3_loss_fast_pct")
            fast_age = tel.get("h1_h3_loss_fast_age_ms")
            if (type(fast_loss) in (float, int) and 0 <= fast_loss <= 100
                    and type(fast_age) in (float, int) and fast_age >= 0
                    and fast_age + cache_age_ms <= FAST_LOSS_MAX_AGE_MS):
                loss = float(fast_loss)
            if st.scan.active:
                measured_loss = tel.get("h1_h4_loss_pct")
                goodput = tel.get("h1_h4_udp_goodput_mbps")
                measured_age = tel.get("sample_age_ms")
            else:
                measured_loss = fast_loss
                goodput = tel.get("h1_h3_udp_goodput_mbps")
                measured_age = fast_age
            if (type(measured_loss) in (float, int) and 0 <= measured_loss <= 100
                    and type(goodput) in (float, int) and 0 <= goodput < float("inf")
                    and type(measured_age) in (float, int) and measured_age >= 0
                    and measured_age + cache_age_ms <= FAST_LOSS_MAX_AGE_MS):
                st.fabric.business_udp_goodput_mbps = float(goodput)
                st.fabric.business_udp_loss_pct = float(measured_loss)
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
        detail = {} if action == "set_business_profile" else self._mirror.apply_command(action, params)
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
        if action == "set_business_profile" and detail["vm"].get("applied") is not True:
            raise CommandRejected("business_profile_rejected", "VM 未接受业务负载设置，请检查场景及基线")
        return detail

    def drain_alerts(self) -> list[Alert]:
        return self._mirror.drain_alerts()
