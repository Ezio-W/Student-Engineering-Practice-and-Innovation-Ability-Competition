"""Read the VM's confirmed defensive rule measurement, never send traffic."""
import json
import math
import os
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def _request_timing(agent_url: str, endpoint: str) -> dict:
    token = os.environ.get("DEFENSE_TIMING_TOKEN")
    if not token:
        config = Path(__file__).resolve().parents[3] / ".defense-timing.token"
        try:
            token = config.read_text().strip()
        except OSError:
            return {"status": "unsupported"}
        if not token:
            return {"status": "unsupported"}
        # Local setup forwards this port over SSH to the VM's loopback service.
        agent_url = "http://127.0.0.1:18091"
    request = Request(f"{agent_url}/api/{endpoint}", data=b"", method="POST",
                      headers={"X-Defense-Timing-Token": token})
    try:
        with urlopen(request, timeout=17 if endpoint == "defense-replay" else 7) as response:
            result = json.loads(response.read(4096))
        status = result.get("status")
        if status == "measured" and endpoint == "defense-replay":
            return result
        ms = result.get("ms")
        if status == "measured" and type(ms) in (int, float) and math.isfinite(ms) and ms >= 0:
            return {"status": "measured", "ms": ms}
        return {"status": status if status in ("busy", "unconfirmed") else "unconfirmed"}
    except HTTPError as exc:
        return {"status": "unsupported" if exc.code in (403, 404, 405) else "unconfirmed"}
    except (URLError, TimeoutError, OSError):
        return {"status": "offline"}
    except (ValueError, AttributeError, OverflowError):
        return {"status": "unconfirmed"}

def measure_vm_defense(agent_url: str) -> dict:
    return _request_timing(agent_url, "defense-timing")


def record_vm_defense(agent_url: str) -> dict:
    return _request_timing(agent_url, "defense-replay")
