"""FastAPI gateway: WS fan-out + command intake + static hosting for /twin /pad.

Tick loop: 10 Hz, one engine.step(dt) then one `state` broadcast, plus `flows`
and any pending `alert` envelopes. Commands are answered 1:1 on the socket that
sent them (`ack` / `error`) and take effect on the next tick.
"""
from __future__ import annotations

import asyncio
import contextlib
import json
import os
import socket
import time
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import topo
from .stage import Stage, judge_playback_order, simulation_recording, vm_recording
from .vm_timing import record_vm_defense
from .vm_suite_recorder import record_vm_five_scenes
from .judge_recording import load_judge_recording
from .active_recording import capture_active_recording
from typing import Literal
from .engine.base import CommandRejected, NetworkEngine
from .engine.mininet import MininetEngine
from .engine.sim import SimEngine
from .protocol import (
    AckData, Command, CommandEnvelope, ErrorData, HelloData, PROTOCOL,
    envelope,
)

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "web"
TICK_HZ = 10.0
DT = 1.0 / TICK_HZ
# 启动脚本通过 DCN_PORT 告知实际监听端口（8000 被占时会自动改用 8001…）
PORT = int(os.environ.get("DCN_PORT", "8000"))
VM_REPLAY_ONLY = os.environ.get("DCN_VM_REPLAY_ONLY") == "1"


# --------------------------------------------------------------------------- #
# websocket hub
# --------------------------------------------------------------------------- #
class Client:
    def __init__(self, ws: WebSocket) -> None:
        self.ws = ws
        self.queue: asyncio.Queue[str] = asyncio.Queue(maxsize=64)
        self.dropped = 0

    async def push(self, msg: dict) -> None:
        try:
            self.queue.put_nowait(json.dumps(msg, ensure_ascii=False))
        except asyncio.QueueFull:
            self.dropped += 1  # 慢客户端直接丢帧，绝不拖累 tick 循环

    async def writer(self) -> None:
        while True:
            text = await self.queue.get()
            await self.ws.send_text(text)


class Hub:
    def __init__(self) -> None:
        self.clients: set[Client] = set()

    async def broadcast(self, msg: dict) -> None:
        for c in list(self.clients):
            await c.push(msg)

    def __len__(self) -> int:
        return len(self.clients)


stage: Stage | None = None
stage_rev = 0
stage_lock = asyncio.Lock()
# Checkpoints are captured once, then navigated without rerunning the engine.
stage_recording: list[Stage] = []
last_stage_results = []
vm_capture_status: dict[str, object] = {
    "running": False,
    "scene_index": 0,
    "total_scenes": 5,
    "scene_label": "",
    "phase_label": "",
    "error": None,
}
sim_engine = SimEngine()
sim_engine.apply_command("set_auto_pilot", {"enabled": True, "predictive_mode": True})
mininet_engine = MininetEngine()
engine: NetworkEngine = mininet_engine if VM_REPLAY_ONLY else sim_engine
hub = Hub()
seq = 0
started_at = time.time()
_bg: list[asyncio.Task] = []


def _seq() -> int:
    global seq
    seq += 1
    return seq


async def tick_loop() -> None:
    while True:
        t0 = asyncio.get_running_loop().time()
        try:
            if vm_capture_status["running"]:
                await asyncio.sleep(0.1)
                continue
            if stage is not None and engine is sim_engine:
                await asyncio.sleep(.1)
                continue
            engine.step(DT)
            if stage is not None:
                engine.drain_alerts()
                await asyncio.sleep(max(0.0, DT - (asyncio.get_running_loop().time() - t0)))
                continue

            for alert in engine.drain_alerts():
                await hub.broadcast(envelope("alert", alert, _seq()))
            if len(hub):
                await hub.broadcast(envelope("state", live_state(), _seq()))
                await hub.broadcast(envelope("flows", {
                    "flows": [f.model_dump(mode="json") for f in (stage.sim if stage else engine).flows()],
                }, _seq()))
        except asyncio.CancelledError:
            raise
        except Exception:  # noqa: BLE001 - one bad tick must never kill the loop
            import traceback
            traceback.print_exc()

        spent = asyncio.get_running_loop().time() - t0
        await asyncio.sleep(max(0.0, DT - spent))


# --------------------------------------------------------------------------- #
# app
# --------------------------------------------------------------------------- #
@contextlib.asynccontextmanager
async def lifespan(app: FastAPI):
    engine.start()
    _bg.append(asyncio.create_task(tick_loop()))
    print(f"[gateway] protocol {PROTOCOL}, engine=sim, tick={TICK_HZ} Hz")
    for ip in local_ips():
        print(f"[gateway] iPad on hotspot -> http://{ip}:{PORT}/pad   (twin: /twin)")
    yield
    for t in _bg:
        t.cancel()
    engine.stop()


app = FastAPI(title="DC Digital Twin Gateway", version="1.0.0", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"],
                   allow_headers=["*"])


def local_ips() -> list[str]:
    ips = set()
    try:
        host = socket.gethostname()
        for info in socket.getaddrinfo(host, None, socket.AF_INET):
            ips.add(info[4][0])
    except OSError:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ips.add(s.getsockname()[0])
        s.close()
    except OSError:
        pass
    filtered = [i for i in ips if not i.startswith("127.")]

    def _priority(ip: str) -> tuple[int, str]:
        # Prefer physical Wi-Fi / hotspot 192.168.* (excluding VMware host-only 192.168.14.1)
        if ip.startswith("192.168.") and ip != "192.168.14.1":
            return (0, ip)
        if ip.startswith("10."):
            return (1, ip)
        if ip == "192.168.14.1":
            return (2, ip)
        return (3, ip)

    return sorted(filtered, key=_priority)


@app.get("/")
async def root():
    return RedirectResponse("/twin")


@app.get("/api/health")
async def health():
    return {
        "ok": True,
        "protocol": PROTOCOL,
        "engine": engine.name,
        "uptime_s": round(time.time() - started_at, 1),
        "clients": len(hub),
        "tick": getattr(engine, "tick", 0),
        "lan_ips": local_ips(),
    }


def _judge_recording_path() -> Path:
    return Path(os.environ.get("DCN_JUDGE_RECORDING", str(ROOT / "judge-recording.json")))


def _on_capture_progress(scene_idx: int, total_scenes: int, scene_label: str, phase_label: str) -> None:
    vm_capture_status.update(
        scene_index=scene_idx,
        total_scenes=total_scenes,
        scene_label=scene_label,
        phase_label=phase_label,
    )


async def _run_vm_suite_capture(path: Path) -> list[Stage]:
    vm_capture_status.update(
        running=True,
        scene_index=1,
        total_scenes=5,
        scene_label="准备连接虚拟机",
        phase_label="检查 :8090 状态",
        error=None,
    )
    try:
        await asyncio.to_thread(
            record_vm_five_scenes,
            mininet_engine.agent_url,
            path,
            ROOT.parent / "output" / "defense-replay",
            _on_capture_progress,
        )
        return await asyncio.to_thread(load_judge_recording, path)
    except Exception as exc:
        vm_capture_status["error"] = str(exc)
        raise
    finally:
        vm_capture_status["running"] = False


@app.get("/api/stage/status")
async def stage_status():
    path = _judge_recording_path()
    recorded_at = None
    if path.is_file():
        recorded_at = datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).isoformat()
    return {
        **vm_capture_status,
        "has_recording": path.is_file(),
        "recorded_at": recorded_at,
        "vm_url": mininet_engine.agent_url,
    }


@app.post("/api/stage/{action}")
async def control_stage(
    action: Literal["start", "next", "previous", "exit", "handoff", "restart", "record-vm", "record-vm-suite"],
    rev: int = -1,
):
    async with stage_lock:
        return await _control_stage(action, rev)


async def _control_stage(action: str, rev: int):
    global stage, stage_rev, stage_recording, last_stage_results
    if action == "record-vm-suite":
        if stage is not None and rev != stage_rev:
            return JSONResponse({"message": "步骤已更新，请重新同步"}, status_code=409)
    elif (action == "start" and stage) or (action != "start" and (not stage or rev != stage_rev)):
        return JSONResponse({"message": "步骤已更新，请重新同步"}, status_code=409)

    if action == "start":
        path = _judge_recording_path()
        if path.is_file():
            try:
                stage_recording = await asyncio.to_thread(load_judge_recording, path)
            except (OSError, ValueError) as exc:
                return JSONResponse({"message": f"答辩快照无法加载：{exc}"}, status_code=422)
        elif engine is mininet_engine:
            try:
                stage_recording = await _run_vm_suite_capture(path)
            except (OSError, ValueError) as exc:
                return JSONResponse({"message": str(exc)}, status_code=503)
        else:
            stage_recording = await asyncio.to_thread(simulation_recording)
        stage_recording = judge_playback_order(stage_recording)
        stage = stage_recording[0]
    elif action == "record-vm-suite":
        path = _judge_recording_path()
        try:
            stage_recording = await _run_vm_suite_capture(path)
        except (OSError, ValueError) as exc:
            return JSONResponse({"message": str(exc)}, status_code=503)
        stage_recording = judge_playback_order(stage_recording)
        stage = stage_recording[0]
    elif action == "record-vm":
        if engine is mininet_engine:
            return JSONResponse({"message": "当前已在回放虚拟机现场遥测"}, status_code=409)
        result = await asyncio.to_thread(record_vm_defense, mininet_engine.agent_url)
        if result.get("status") != "measured":
            return JSONResponse({"message": "虚拟机录制未完成，请检查 SSH 隧道与计时服务"}, status_code=503)
        try:
            stage_recording = vm_recording(result)
        except ValueError as exc:
            return JSONResponse({"message": str(exc)}, status_code=502)
        stage = stage_recording[0]
    elif action in ("restart", "previous", "next"):
        index = 0 if action == "restart" else stage.index + (1 if action == "next" else -1)
        if not 0 <= index < len(stage_recording):
            return JSONResponse({"message": "已到回放边界"}, status_code=409)
        stage = stage_recording[index]
    else:
        if action == "handoff":
            if stage.index != len(stage_recording) - 1:
                return JSONResponse({"message": "请先完成演示"}, status_code=409)
            last_stage_results = stage.history
            if engine is sim_engine:
                sim_engine.reset()
                sim_engine.apply_command("set_auto_pilot", {"enabled": True, "predictive_mode": True})
        stage = None
        stage_recording.clear()
    stage_rev += 1
    if stage:
        stage.frame["stage"]["rev"] = stage_rev
    await hub.broadcast(envelope("state", live_state(), _seq()))
    return {"ok": True, "revision": stage_rev}


@app.get("/api/stage/results")
async def stage_results():
    return stage.history if stage else last_stage_results


@app.get("/api/state")
async def state():
    if stage is not None:
        return JSONResponse(stage.frame)
    return JSONResponse(json.loads(engine.snapshot().model_dump_json()))


@app.get("/api/flows")
async def flows():
    return JSONResponse(json.loads(json.dumps(
        [f.model_dump(mode="json") for f in (stage.sim if stage else engine).flows()], ensure_ascii=False)))


@app.post("/api/command")
async def command(cmd: Command):
    """REST twin of the WS command channel -- handy for curl and for the smoke test."""
    try:
        detail = _dispatch_command(cmd.action.value, cmd.params)
    except CommandRejected as e:
        return JSONResponse({"ok": False, "code": e.code, "message": e.message},
                            status_code=400)
    return JSONResponse({"ok": True, "action": cmd.action.value, "detail": detail})


def _dispatch_command(action: str, params: dict) -> dict:
    global engine
    if VM_REPLAY_ONLY:
        raise CommandRejected("read_only", "当前预览只读取虚拟机遥测，不发送控制指令")
    if stage is not None:
        raise CommandRejected("stage", "逐步演示中，请等待交接")
    if action == "set_engine":
        target = str(params.get("engine", "sim"))
        auto_policy = {"enabled": True, "predictive_mode": True}
        if target == "mininet":
            if not mininet_engine.check_health():
                raise CommandRejected("engine_unavailable", f"Mininet VM ({mininet_engine.agent_url}) 未响应")
            mininet_engine.start()
            engine = mininet_engine
            try:
                engine.apply_command("set_auto_pilot", auto_policy)
            except Exception:
                pass
            return {"engine": "mininet", "url": mininet_engine.agent_url, "auto_pilot": True}
        engine = sim_engine
        engine.apply_command("set_auto_pilot", auto_policy)
        return {"engine": "sim", "auto_pilot": True}
    if action == "set_auto_pilot":
        params = {**params, "predictive_mode": True}  # Passive arm is offline only.
    return engine.apply_command(action, params)


def live_state():
    """Snapshot with the live client count filled in (initial push included)."""
    if stage is not None:
        return stage.frame
    st = engine.snapshot()
    st.fabric.clients = len(hub)
    return st


@app.websocket("/ws")
async def ws_endpoint(ws: WebSocket):
    await ws.accept()
    client = Client(ws)
    hub.clients.add(client)
    writer = asyncio.create_task(client.writer())
    try:
        # 连接即推送一帧完整现场：hello + state(含活跃告警) + flows，
        # 保证 iPad 在演示中途接入也能立刻看到与现场一致的画面。
        await client.push(envelope("hello", HelloData(
            engine=engine.name,
            engines_available=["sim", "mininet"],
            tick_hz=TICK_HZ,
            server_time_ms=time.time() * 1000.0,
            topology=topo.topology_doc(),
        ), _seq()))
        await client.push(envelope("state", live_state(), _seq()))
        await client.push(envelope("flows", {
            "flows": [f.model_dump(mode="json") for f in (stage.sim if stage else engine).flows()],
        }, _seq()))
        while True:
            raw = await ws.receive_text()
            try:
                parsed = json.loads(raw)
                if isinstance(parsed, dict) and parsed.get("type") == "ui_sync" and isinstance(parsed.get("data"), dict):
                    await hub.broadcast(envelope("ui_sync", parsed["data"], _seq()))
                    continue
            except Exception:
                pass
            try:
                env = CommandEnvelope.model_validate_json(raw)
            except Exception as e:  # noqa: BLE001 - report, never crash the socket
                await client.push(envelope("error", ErrorData(
                    code="bad_envelope", message=f"报文不符合协议: {e}"), _seq()))
                continue
            try:
                detail = _dispatch_command(env.data.action.value, env.data.params)
            except CommandRejected as e:
                await client.push(envelope("error", ErrorData(
                    action=env.data.action.value, code=e.code,
                    message=e.message), _seq(), ts=env.ts))
                continue
            await client.push(envelope("ack", AckData(
                action=env.data.action.value, detail=detail,
                message=f"{env.data.action.value} applied"), _seq(), ts=env.ts))
            await client.push(envelope("state", engine.snapshot(), _seq()))
    except WebSocketDisconnect:
        pass
    finally:
        hub.clients.discard(client)
        writer.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await writer


app.mount("/twin", StaticFiles(directory=WEB / "twin", html=True), name="twin")
app.mount("/pad", StaticFiles(directory=WEB / "pad", html=True), name="pad")
app.mount("/shared", StaticFiles(directory=WEB / "shared"), name="shared")


def main() -> None:
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=PORT, log_level="info")


if __name__ == "__main__":
    main()
