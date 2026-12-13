from __future__ import annotations

import httpx
from engine_base import NetworkEngine
from engine_simulator import SimulatorEngine
from models import CommandRequest, FlowRule, SystemSnapshot


class MininetEngine(NetworkEngine):
    """Live Mininet + OS-Ken/Ryu SDN controller engine with safe fallback delegation."""

    def __init__(self, controller_url: str, fallback: SimulatorEngine) -> None:
        self.controller_url = controller_url.rstrip("/")
        self.fallback = fallback
        self.connected = False
        self._live_rules: list[FlowRule] = []

    async def tick(self) -> None:
        await self.fallback.tick()
        try:
            async with httpx.AsyncClient(timeout=1.2) as client:
                resp = await client.get(f"{self.controller_url}/sdn/flows")
                if resp.status_code == 200:
                    data = resp.json()
                    self._live_rules = [FlowRule(**item) for item in data.get("rules", [])]
                    self.connected = True
                else:
                    self.connected = False
        except Exception:
            self.connected = False

    async def apply_command(self, cmd: CommandRequest) -> SystemSnapshot:
        await self.fallback.apply_command(cmd)
        endpoint_map = {
            "set_meter_limit": ("/sdn/policy/meter", {"limit_mbps": cmd.value}),
            "toggle_scrubber": ("/sdn/policy/divert_scrubber", {"enabled": bool(cmd.value)}),
            "toggle_micro_segmentation": ("/sdn/policy/micro_segment", {"enabled": bool(cmd.value)}),
            "toggle_dynamic_reroute": ("/sdn/policy/reroute", {"enabled": bool(cmd.value)}),
            "reset": ("/sdn/reset", {}),
        }
        if cmd.action in endpoint_map:
            path, payload = endpoint_map[cmd.action]
            try:
                async with httpx.AsyncClient(timeout=1.5) as client:
                    resp = await client.post(f"{self.controller_url}{path}", json=payload)
                    self.connected = resp.status_code == 200
            except Exception:
                self.connected = False
        return self.get_snapshot()

    def get_snapshot(self) -> SystemSnapshot:
        snap = self.fallback.get_snapshot()
        snap.engine_mode = "mininet"
        snap.mininet_connected = self.connected
        snap.mininet_url = self.controller_url
        if self.connected and self._live_rules:
            snap.flow_rules = self._live_rules
        return snap

    async def reset(self) -> SystemSnapshot:
        await self.fallback.reset()
        try:
            async with httpx.AsyncClient(timeout=1.5) as client:
                await client.post(f"{self.controller_url}/sdn/reset", json={})
        except Exception:
            self.connected = False
        return self.get_snapshot()
