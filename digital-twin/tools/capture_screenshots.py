#!/usr/bin/env python3
"""Capture fresh v1.1 10 Hz PBR live screenshots from the running web app.

Starts:
  - digital-twin/backend (FastAPI + SimEngine 10 Hz on 127.0.0.1:8000)
  - frontend (Vite dev server on 127.0.0.1:5173)
  - Headless Chrome with CDP on :9229

Captures:
  - docs/app_screenshots/01_twin_physical_ddos.png (1600x960)
  - docs/app_screenshots/02_twin_thermal_hotspot.png (1600x960)
  - docs/app_screenshots/03_twin_42u_micro_seg.png (1600x960)
  - docs/app_screenshots/04_pad_field_console.png (1180x820)
  - .presentation-redesign/cover.png (570x653 crop from 01)
  - .presentation-redesign/inspection.png (820x547 crop from 03)
"""
from __future__ import annotations

import asyncio
import base64
import json
import os
import shutil
import subprocess
import time
import urllib.request
from pathlib import Path
from typing import Any

import websockets
from PIL import Image

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_PY = ROOT_DIR / "backend" / ".venv" / "bin" / "python"
BACKEND_DIR = ROOT_DIR / "digital-twin" / "backend"
FRONTEND_DIR = ROOT_DIR / "frontend"
VITE_BIN = FRONTEND_DIR / "node_modules" / ".bin" / "vite"
CHROME_BIN = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
CDP_PORT = 9229


def http_get_json(url: str, timeout: float = 2.0) -> Any:
    with urllib.request.urlopen(url, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def post_cmd(action: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
    req = urllib.request.Request(
        "http://127.0.0.1:8000/api/command",
        data=json.dumps({"action": action, "params": params or {}}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=3.0) as r:
        return json.loads(r.read().decode("utf-8"))


def wait_ready(url: str, timeout_s: float = 20.0) -> None:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.0) as r:
                if r.status == 200:
                    return
        except Exception:
            time.sleep(0.25)
    raise RuntimeError(f"Service did not become ready: {url}")


async def cdp_capture(
    ws_url: str,
    page_url: str,
    width: int,
    height: int,
    wait_s: float,
    out_path: Path,
) -> None:
    async with websockets.connect(ws_url, max_size=50_000_000) as ws:
        msg_id = 0

        async def call(method: str, params: dict[str, Any] | None = None) -> Any:
            nonlocal msg_id
            msg_id += 1
            cur_id = msg_id
            await ws.send(json.dumps({"id": cur_id, "method": method, "params": params or {}}))
            while True:
                raw = await asyncio.wait_for(ws.recv(), timeout=20.0)
                data = json.loads(raw)
                if data.get("id") == cur_id:
                    if "error" in data:
                        raise RuntimeError(f"CDP {method} error: {data['error']}")
                    return data.get("result", {})

        await call("Page.enable")
        await call(
            "Emulation.setDeviceMetricsOverride",
            {"width": width, "height": height, "deviceScaleFactor": 1, "mobile": False},
        )
        await call("Page.navigate", {"url": page_url})
        await asyncio.sleep(wait_s)
        res = await call("Page.captureScreenshot", {"format": "png"})
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_bytes(base64.b64decode(res["data"]))
        print(f"Captured {out_path} ({width}x{height})")


async def run_captures() -> None:
    targets = http_get_json(f"http://127.0.0.1:{CDP_PORT}/json")
    page_target = next((t for t in targets if t.get("type") == "page"), None)
    if not page_target:
        raise RuntimeError("No CDP page target found")
    ws_url = page_target["webSocketDebuggerUrl"]

    # 1) Shot 1: 9G DDoS Auto-Pilot mitigated in Physical View (A2 cooled, B3 scrubbing)
    post_cmd("reset")
    post_cmd("set_auto_pilot", {"enabled": True})
    post_cmd("inject_ddos", {"target_rack": "A2", "intensity_gbps": 9.0})
    for _ in range(30):
        st = http_get_json("http://127.0.0.1:8000/api/state")
        if st["policies"]["scrub"] and st["fabric"]["loss_pct"] <= 0.1:
            break
        await asyncio.sleep(0.25)
    await asyncio.sleep(1.5)
    await cdp_capture(
        ws_url,
        "http://127.0.0.1:5173/twin?view=physical",
        1600,
        960,
        4.2,
        ROOT_DIR / "docs" / "app_screenshots" / "01_twin_physical_ddos.png",
    )

    # 2) Shot 4: iPad Field Console in the exact same 9G Auto-Pilot state
    await cdp_capture(
        ws_url,
        "http://127.0.0.1:5173/pad",
        1180,
        820,
        2.5,
        ROOT_DIR / "docs" / "app_screenshots" / "04_pad_field_console.png",
    )

    # 3) Shot 2: 9G DDoS Hotspot (Auto-Pilot OFF, Thermal View)
    post_cmd("set_auto_pilot", {"enabled": False})
    post_cmd("reset")
    post_cmd("inject_ddos", {"target_rack": "A2", "intensity_gbps": 9.0})
    await asyncio.sleep(3.5)
    await cdp_capture(
        ws_url,
        "http://127.0.0.1:5173/twin?view=thermal",
        1600,
        960,
        4.2,
        ROOT_DIR / "docs" / "app_screenshots" / "02_twin_thermal_hotspot.png",
    )

    # 4) Shot 3: East-West Scan + Micro-Isolation (X-Ray + Rack-A2 42U Inspector)
    post_cmd("reset")
    post_cmd("inject_scan", {"src_host": "host3"})
    post_cmd("micro_isolate", {"enabled": True})
    await asyncio.sleep(1.2)
    await cdp_capture(
        ws_url,
        "http://127.0.0.1:5173/twin?view=xray&rack=A2&tab=inspector",
        1600,
        960,
        4.2,
        ROOT_DIR / "docs" / "app_screenshots" / "03_twin_42u_micro_seg.png",
    )

    # 5) Shot 5: Anti-PingPong + Online Calibration (B3 -25% cooling + 9G DDoS -> prio=320 hybrid_guard)
    post_cmd("reset")
    post_cmd("set_auto_pilot", {"enabled": True, "predictive_mode": True, "online_calibration": True})
    post_cmd("set_rack_cooling", {"rack": "B3", "airflow_scale": 0.75})
    await asyncio.sleep(2.8)
    post_cmd("inject_ddos", {"target_rack": "A2", "intensity_gbps": 9.0})
    for _ in range(30):
        st = http_get_json("http://127.0.0.1:8000/api/state")
        if st["policies"].get("hybrid_guard"):
            break
        await asyncio.sleep(0.25)
    await asyncio.sleep(1.0)
    await cdp_capture(
        ws_url,
        "http://127.0.0.1:5173/twin?view=thermal",
        1600,
        960,
        4.2,
        ROOT_DIR / "docs" / "app_screenshots" / "05_twin_antipingpong.png",
    )

    # Reset cleanly before exit
    post_cmd("reset")
    post_cmd("set_auto_pilot", {"enabled": False})


def _is_up(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=1.0) as r:
            return r.status == 200
    except Exception:
        return False


def make_crops() -> None:
    assets_dir = ROOT_DIR / "output" / "presentation" / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)
    redesign_dir = ROOT_DIR / ".presentation-redesign"
    redesign_dir.mkdir(parents=True, exist_ok=True)

    img1 = Image.open(ROOT_DIR / "docs" / "app_screenshots" / "01_twin_physical_ddos.png")
    img2 = Image.open(ROOT_DIR / "docs" / "app_screenshots" / "02_twin_thermal_hotspot.png")
    img3 = Image.open(ROOT_DIR / "docs" / "app_screenshots" / "03_twin_42u_micro_seg.png")
    img4 = Image.open(ROOT_DIR / "docs" / "app_screenshots" / "04_pad_field_console.png")
    img5 = Image.open(ROOT_DIR / "docs" / "app_screenshots" / "05_twin_antipingpong.png")

    img1.crop((200, 322, 200 + 524, 322 + 600)).resize((570, 653), Image.Resampling.LANCZOS).save(
        redesign_dir / "cover.png", format="PNG"
    )
    img3.crop((10, 320, 10 + 820, 320 + 547)).save(redesign_dir / "inspection.png", format="PNG")

    # Presentation showcase crops (1600x960 source -> crisp aspect-matched PNGs)
    img1.crop((8, 178, 1222, 926)).save(assets_dir / "crop_01_room.png", format="PNG")
    img2.crop((8, 304, 1222, 926)).save(assets_dir / "crop_02_thermal.png", format="PNG")
    img3.crop((420, 304, 1595, 926)).save(assets_dir / "crop_03_42u.png", format="PNG")
    img4.save(assets_dir / "pad_04.png", format="PNG")
    img5.crop((8, 304, 1222, 926)).save(assets_dir / "crop_05_pingpong.png", format="PNG")
    print("Generated output/presentation/assets/{crop_01_room,crop_02_thermal,crop_03_42u,pad_04,crop_05_pingpong}.png")


def main() -> None:
    profile_dir = Path("/tmp/dcn_shot_profile")
    shutil.rmtree(profile_dir, ignore_errors=True)

    env = dict(os.environ)
    env["PYTHONPATH"] = str(BACKEND_DIR)
    env["DCN_PORT"] = "8000"
    env["PYTHONIOENCODING"] = "utf-8"
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    backend_proc = None
    if not _is_up("http://127.0.0.1:8000/api/health"):
        backend_proc = subprocess.Popen(
            [str(BACKEND_PY), "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000", "--log-level", "warning"],
            cwd=str(BACKEND_DIR),
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    frontend_proc = None
    if not _is_up("http://127.0.0.1:5173/"):
        frontend_proc = subprocess.Popen(
            [str(VITE_BIN), "--host", "127.0.0.1", "--port", "5173"],
            cwd=str(FRONTEND_DIR),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    chrome_proc = subprocess.Popen(
        [
            CHROME_BIN,
            "--headless=new",
            "--disable-gpu-sandbox",
            "--use-gl=angle",
            "--use-angle=swiftshader",
            "--enable-unsafe-swiftshader",
            f"--remote-debugging-port={CDP_PORT}",
            f"--user-data-dir={profile_dir}",
            "--hide-scrollbars",
            "about:blank",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )

    try:
        wait_ready("http://127.0.0.1:8000/api/health", timeout_s=20.0)
        wait_ready("http://127.0.0.1:5173/", timeout_s=20.0)
        wait_ready(f"http://127.0.0.1:{CDP_PORT}/json/version", timeout_s=15.0)
        asyncio.run(run_captures())
        make_crops()
    finally:
        for p in (chrome_proc, frontend_proc, backend_proc):
            if p is None:
                continue
            try:
                p.terminate()
                p.wait(timeout=3)
            except Exception:
                try:
                    p.kill()
                except Exception:
                    pass
        shutil.rmtree(profile_dir, ignore_errors=True)


if __name__ == "__main__":
    main()
