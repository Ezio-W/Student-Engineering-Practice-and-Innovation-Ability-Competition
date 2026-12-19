"""Read-only VM network observations for the presenter snapshot."""
import json
import math
from datetime import datetime, timezone
from urllib.request import urlopen


def _number(value, ceiling):
    if type(value) in (int, float) and 0 <= value <= ceiling and math.isfinite(value):
        return value
    return None


def read_vm_network(agent_url: str) -> dict:
    try:
        with urlopen(f"{agent_url}/api/telemetry", timeout=1.5) as response:
            raw = json.loads(response.read(512 * 1024))
    except (OSError, ValueError):
        return {"status": "offline"}
    if not isinstance(raw, dict) or raw.get("ok") is not True:
        return {"status": "unavailable"}
    flows = raw.get("flows")
    if not isinstance(flows, list) or not flows:
        return {"status": "unavailable"}

    # Older agents can publish placeholder ping figures during reset.
    # Do not present those figures as timed observations.
    fresh = _number(raw.get("sample_age_ms"), 10000) is not None
    attack = raw.get("attack")
    scan = raw.get("scan")
    scenario = ("链路故障" if raw.get("spine1_down") is True
                else "异常流量" if isinstance(attack, dict) and attack.get("active") is True
                else "扫描告警" if isinstance(scan, dict) and scan.get("active") is True
                else "基线")
    probe = "h1_h4" if scenario == "扫描告警" else "h1_h3"
    loss = _number(raw.get(f"{probe}_loss_pct"), 100) if fresh else None
    rtt = _number(raw.get(f"{probe}_rtt_ms"), 10000) if fresh else None
    rules = sorted({f["cookie"] for f in flows if isinstance(f, dict)
                    and f.get("cookie") in ("0x3ea", "0x3e9", "0x3ed", "0x3eb", "0x3ec")})
    h3 = [f for f in flows if isinstance(f, dict)
          and isinstance(f.get("match"), dict) and f["match"].get("switch") == "s2"
          and "nw_dst=10.0.2.3" in str(f["match"].get("raw"))
          and ": " in str(f.get("actions")) and "output:3" in str(f.get("actions"))]
    counter = max(h3, key=lambda f: _number(f.get("priority"), 65535) or 0, default=None)
    return {
        "status": "measured",
        "received_at": datetime.now(timezone.utc).isoformat(),
        "scenario": scenario,
        "probe_path": probe.replace("_", " → "),
        "configured_gbps": (_number(attack.get("intensity_gbps"), 100)
                            if scenario == "异常流量" else None),
        "rules": rules,
        "flow_count": len(flows),
        "sample_age_ms": raw.get("sample_age_ms") if fresh else None,
        "loss_pct": loss,
        "rtt_ms": rtt if rtt and loss is not None and loss < 100 else None,
        "forward_counter": ({"cookie": counter.get("cookie"),
                             "duration_s": _number(counter.get("duration_s"), 1e9),
                             "bytes": _number(counter.get("byte_count"), 2**64)}
                            if fresh and counter else None),
    }

def forwarding_mbps(previous: dict | None, current: dict) -> float | None:
    """Rate from one unchanged s2→h3 flow, not total network throughput."""
    a = previous and previous.get("forward_counter")
    b = current.get("forward_counter")
    if not a or not b or a["cookie"] != b["cookie"]:
        return None
    if any(x is None for x in (a["duration_s"], b["duration_s"], a["bytes"], b["bytes"])):
        return None
    dt = b["duration_s"] - a["duration_s"]
    if dt <= 0 or b["bytes"] < a["bytes"]:
        return None
    return (b["bytes"] - a["bytes"]) * 8 / dt / 1e6
