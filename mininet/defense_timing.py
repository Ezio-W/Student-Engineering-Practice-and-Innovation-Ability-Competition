"""Time one defensive OpenFlow rule on a temporary OVS bridge with no ports."""
import re
import subprocess
import threading
import time
from uuid import uuid4

_lock = threading.Lock()
_COOKIE = "0xdefe0001"


def measure_defense():
    if not _lock.acquire(blocking=False):
        return {"status": "busy"}
    bridge = "dt" + uuid4().hex[:12]

    def run(*args):
        return subprocess.run(args, capture_output=True, text=True, check=True, timeout=1.5).stdout

    try:
        run("ovs-vsctl", "--timeout=1", "add-br", bridge, "--", "set", "Bridge", bridge,
            "protocols=OpenFlow13", "fail_mode=secure")
        ofctl = ("ovs-ofctl", "-O", "OpenFlow13")
        start = time.perf_counter_ns()
        run(*ofctl, "add-flow", bridge, f"cookie={_COOKIE},table=0,priority=10,actions=drop")
        actual = run(*ofctl, "dump-flows", bridge, f"cookie={_COOKIE}/-1")
        if not re.search(r"\bcookie=0xdefe0001\b[^\n]*\bactions=drop\s*$", actual, re.M):
            return {"status": "unconfirmed"}
        return {"status": "measured", "ms": (time.perf_counter_ns() - start) / 1e6}
    except (OSError, subprocess.SubprocessError):
        return {"status": "unconfirmed"}
    finally:
        try:
            run("ovs-vsctl", "--timeout=1", "--if-exists", "del-br", bridge)
        except (OSError, subprocess.SubprocessError):
            pass
        finally:
            _lock.release()


def record_defense():
    """Run without presenter pauses and record completed steps on the VM clock."""
    if not _lock.acquire(blocking=False):
        return {"status": "busy"}
    run_id = uuid4().hex
    bridge = "dt" + run_id[:12]
    ofctl = ("ovs-ofctl", "-O", "OpenFlow13")
    frames = []
    started = time.perf_counter_ns()
    last = started

    def run(*args):
        return subprocess.run(args, capture_output=True, text=True, check=True, timeout=1.5).stdout

    def frame(step, evidence):
        nonlocal last
        now = time.perf_counter_ns()
        frames.append({"step": step, "evidence": evidence, "ms": (now - last) / 1e6,
                       "total_ms": (now - started) / 1e6})
        last = now

    selector = f"cookie={_COOKIE}/-1"
    try:
        run("ovs-vsctl", "--timeout=1", "add-br", bridge, "--", "set", "Bridge", bridge,
            "protocols=OpenFlow13", "fail_mode=secure")
        ports = run("ovs-vsctl", "--timeout=1", "list-ports", bridge)
        if ports.strip():
            return {"status": "unconfirmed"}
        frame("prepare", {"bridge": bridge, "ports": 0})
        before = run(*ofctl, "dump-flows", bridge, selector)
        if _COOKIE in before:
            return {"status": "unconfirmed"}
        frame("baseline", {"rules": 0, "cookie": _COOKIE})
        run(*ofctl, "add-flow", bridge, f"cookie={_COOKIE},table=0,priority=10,actions=drop")
        frame("apply", {"cookie": _COOKIE, "action": "drop"})
        actual = run(*ofctl, "dump-flows", bridge, selector)
        match = re.search(r"\bcookie=0xdefe0001\b[^\n]*\bactions=drop\s*$", actual, re.M)
        if not match:
            return {"status": "unconfirmed"}
        frame("confirm", {"ovs": match.group(0).strip()})
        run("ovs-vsctl", "--timeout=1", "--if-exists", "del-br", bridge)
        if bridge in run("ovs-vsctl", "--timeout=1", "list-br").splitlines():
            return {"status": "unconfirmed"}
        frame("cleanup", {"bridge": bridge, "present": False})
        return {"status": "measured", "id": run_id, "frames": frames}
    except (OSError, subprocess.SubprocessError):
        return {"status": "unconfirmed"}
    finally:
        try:
            if not frames or frames[-1]["step"] != "cleanup":
                run("ovs-vsctl", "--timeout=1", "--if-exists", "del-br", bridge)
        except (OSError, subprocess.SubprocessError):
            pass
        finally:
            _lock.release()
