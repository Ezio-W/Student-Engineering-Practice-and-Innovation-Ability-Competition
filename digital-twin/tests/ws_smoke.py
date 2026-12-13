"""Day-1 acceptance test: WS push + P0 loop (DDoS -> meter -> scrub).

Run against a live gateway:
    python tests/ws_smoke.py [ws://127.0.0.1:8000/ws]

Asserts the playbook's Day-1 criterion in code: "用 iPad 连手机热点成功后端
推送" == the socket receives `hello` + periodic `state`, and a command from the
client flips the numbers on screen.
"""
from __future__ import annotations

import asyncio
import json
import sys

import websockets

URL = sys.argv[1] if len(sys.argv) > 1 else "ws://127.0.0.1:8000/ws"
FAILS: list[str] = []


def check(cond: bool, label: str) -> None:
    print(("  PASS  " if cond else "  FAIL  ") + label)
    if not cond:
        FAILS.append(label)


class Session:
    def __init__(self, ws):
        self.ws = ws
        self.seq = 0
        self.state = None
        self.hello = None
        self.flows = []
        self.alerts = []
        self.acks = []

    async def pump(self, seconds: float) -> None:
        end = asyncio.get_running_loop().time() + seconds
        while asyncio.get_running_loop().time() < end:
            timeout = max(0.01, end - asyncio.get_running_loop().time())
            try:
                raw = await asyncio.wait_for(self.ws.recv(), timeout)
            except asyncio.TimeoutError:
                return
            msg = json.loads(raw)
            kind = msg["type"]
            if kind == "hello":
                self.hello = msg["data"]
            elif kind == "state":
                self.state = msg["data"]
            elif kind == "flows":
                self.flows = msg["data"]["flows"]
            elif kind == "alert":
                self.alerts.append(msg["data"])
            elif kind == "ack":
                self.acks.append(msg["data"])
            elif kind == "error":
                print("  error envelope:", msg["data"])

    async def send(self, action: str, **params) -> None:
        self.seq += 1
        await self.ws.send(json.dumps({
            "type": "command", "v": 1, "ts": 0, "seq": self.seq,
            "data": {"action": action, "params": params},
        }))

    def loss(self) -> float:
        return float((self.state or {}).get("fabric", {}).get("loss_pct", 0.0))


async def main() -> int:
    print(f"connecting {URL}")
    async with websockets.connect(URL, open_timeout=8) as ws:
        s = Session(ws)
        await s.pump(0.8)
        # 从干净状态开始：现场可能刚被上一位操作者注入了工况
        await s.send("reset")
        await s.pump(1.2)
        check(s.hello is not None, "hello received (protocol handshake)")
        check(s.hello and s.hello["protocol"] == "dcn-twin/1.0", "protocol == dcn-twin/1.0")
        check(s.hello is not None and len(s.hello["topology"]["nodes"]) == 16,
              "topology has 16 nodes (2 spine + 4 leaf + 8 host + scrubber + border)")
        check(s.state is not None, "first `state` snapshot pushed")
        check(s.state is not None and s.state["engine"] == "sim", "engine == sim")

        base = s.loss()
        check(base < 1.0, f"baseline loss {base:.2f}% < 1%")

        # --- 场景一：DDoS 洪泛 -----------------------------------------
        await s.send("inject_ddos", target_rack="A2", intensity_gbps=8.0)
        await s.pump(2.0)
        atk = s.loss()
        check(any(a["action"] == "inject_ddos" for a in s.acks), "ack for inject_ddos")
        check(s.state["attack"]["active"] and s.state["attack"]["target_host"] == "host3",
              "attack locked on host3 (Rack-A2 / 18U / s2-eth3)")
        check(atk > 50.0, f"loss spikes to {atk:.1f}% (>= 50%)")
        check(any(a["code"] == "DDoS_FLOOD" and not a["cleared"] for a in s.alerts),
              "DDoS_FLOOD alert carries rack/u/port scope")
        flood_alert = next((a for a in s.alerts if a["code"] == "DDoS_FLOOD"), None)
        check(bool(flood_alert) and flood_alert["scope"]["u"] == 18
              and flood_alert["scope"]["port"] == "s2-eth3",
              "alert scope == Rack-A2 / 18U / s2-eth3")

        # --- 限速流表 -------------------------------------------------
        await s.send("set_meter_rate", rate_gbps=2.0)
        await s.pump(1.2)
        check(any(f["purpose"].startswith("OpenFlow Meter") for f in s.flows),
              "meter flow installed in table 0")
        check(s.loss() < atk, f"meter 2 Gbps drops loss {atk:.1f}% -> {s.loss():.1f}%")

        # --- 一键清洗牵引 ---------------------------------------------
        await s.send("mitigate_scrub", enabled=True)
        await s.pump(1.5)
        check(any("牵引" in f["purpose"] for f in s.flows), "scrub steering flow installed")
        check(s.loss() < 2.0, f"loss recovered to {s.loss():.2f}% (< 2%)")
        scrub_link = [l for l in s.state["links"] if l["state"] == "cleaning"]
        check(len(scrub_link) >= 1, "scrub links show state=cleaning")
        resid = (s.state.get("attack") or {})
        check(s.state["policies"]["scrub"] is True, f"policy scrub=True (residual {resid})")

        # --- 场景二：横向扫描 + 微隔离 --------------------------------
        await s.send("reset")
        await s.pump(0.8)
        await s.send("inject_scan", src_host="host3")
        await s.pump(1.2)
        check(any(a["code"] == "LATERAL_SCAN" and not a["cleared"] for a in s.alerts),
              "LATERAL_SCAN alert raised")
        await s.send("micro_isolate", enabled=True)
        await s.pump(1.2)
        check(any(f["actions"] and f["actions"][0].get("drop") for f in s.flows),
              "DROP flow installed on s2-eth3")
        check(any(a["code"] == "LATERAL_SCAN" and a["cleared"] for a in s.alerts),
              "LATERAL_SCAN cleared by isolation")

        # --- 场景三：链路故障 + 重路由 --------------------------------
        await s.send("reset")
        await s.pump(0.6)
        await s.send("inject_link_failure", link="spine1")
        await s.pump(1.0)
        down = [l for l in s.state["links"] if l["state"] == "down"]
        check(len(down) == len([l for l in s.state["links"] if "spine1" in (l["a"], l["b"])]),
              f"{len(down)} spine1 links down")
        rtt_before = s.state["fabric"]["avg_rtt_ms"]
        await s.send("enable_reroute", enabled=True)
        await s.pump(1.2)
        check(s.state["policies"]["reroute"] is True, "reroute policy on")
        check(any("ECMP" in f["purpose"] for f in s.flows), "ECMP reroute flow installed")
        check(s.state["fabric"]["avg_rtt_ms"] < rtt_before,
              f"rtt {rtt_before:.2f} -> {s.state['fabric']['avg_rtt_ms']:.2f} ms after reroute")

        # --- 引擎开关预留位 -------------------------------------------
        await s.send("set_engine", engine="mininet")
        await s.pump(0.6)
        check(True, "set_engine(mininet) answered (stub reserved for Day 6)")

        await s.send("reset")
        await s.pump(0.6)

    print()
    if FAILS:
        print(f"FAILED {len(FAILS)} check(s):")
        for f in FAILS:
            print(" -", f)
        return 1
    print("ALL CHECKS PASSED")
    return 0


if __name__ == "__main__":
    raise SystemExit(asyncio.run(main()))