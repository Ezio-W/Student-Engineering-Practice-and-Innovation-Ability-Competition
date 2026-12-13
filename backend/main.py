from __future__ import annotations

import asyncio
import os
import socket
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from engine_base import NetworkEngine
from engine_mininet import MininetEngine
from engine_simulator import SimulatorEngine
from models import CommandRequest, EngineSwitchRequest, SystemSnapshot


def detect_lan_ip() -> str:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.connect(("8.8.8.8", 80))
        return sock.getsockname()[0]
    except Exception:
        return "127.0.0.1"
    finally:
        sock.close()


LAN_IP = detect_lan_ip()
LAN_URLS = {
    "twin_local": "http://localhost:5173/twin",
    "pad_lan": f"http://{LAN_IP}:5173/pad",
    "twin_lan": f"http://{LAN_IP}:5173/twin",
}

sim_engine = SimulatorEngine(lan_urls=LAN_URLS)
mininet_url = os.getenv("MININET_CONTROLLER_URL", "http://192.168.56.101:8080")
mininet_engine = MininetEngine(controller_url=mininet_url, fallback=sim_engine)
active_engine: NetworkEngine = sim_engine

connected_clients: set[WebSocket] = set()


async def broadcast_snapshot(snap: SystemSnapshot) -> None:
    if not connected_clients:
        return
    payload = {"type": "snapshot", "data": snap.model_dump()}
    stale: list[WebSocket] = []
    for ws in list(connected_clients):
        try:
            await ws.send_json(payload)
        except Exception:
            stale.append(ws)
    for ws in stale:
        connected_clients.discard(ws)


async def telemetry_loop() -> None:
    while True:
        await asyncio.sleep(1.0)
        await active_engine.tick()
        await broadcast_snapshot(active_engine.get_snapshot())


@asynccontextmanager
async def lifespan(_: FastAPI):
    task = asyncio.create_task(telemetry_loop())
    try:
        yield
    finally:
        task.cancel()


app = FastAPI(title="DCIM + SDN Digital Twin Gateway", version="1.0.0", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/api/health")
async def health():
    snap = active_engine.get_snapshot()
    return {
        "status": "ok",
        "engine_mode": snap.engine_mode,
        "mininet_connected": snap.mininet_connected,
        "lan_urls": LAN_URLS,
    }


@app.get("/api/state", response_model=SystemSnapshot)
async def get_state():
    return active_engine.get_snapshot()


@app.post("/api/command", response_model=SystemSnapshot)
async def post_command(cmd: CommandRequest):
    snap = await active_engine.apply_command(cmd)
    await broadcast_snapshot(snap)
    return snap


@app.post("/api/engine", response_model=SystemSnapshot)
async def switch_engine(req: EngineSwitchRequest):
    global active_engine
    if req.controller_url:
        mininet_engine.controller_url = req.controller_url.rstrip("/")
    if req.mode == "mininet":
        active_engine = mininet_engine
        sim_engine._add_log("info", f"Switched engine -> Mininet SDN ({mininet_engine.controller_url})")
    else:
        active_engine = sim_engine
        sim_engine._add_log("info", "Switched engine -> Built-in Python Simulator")
    await active_engine.tick()
    snap = active_engine.get_snapshot()
    await broadcast_snapshot(snap)
    return snap


@app.websocket("/ws")
async def websocket_endpoint(ws: WebSocket):
    await ws.accept()
    connected_clients.add(ws)
    await ws.send_json({"type": "snapshot", "data": active_engine.get_snapshot().model_dump()})
    try:
        while True:
            msg = await ws.receive_json()
            cmd = CommandRequest(**msg)
            snap = await active_engine.apply_command(cmd)
            await broadcast_snapshot(snap)
    except WebSocketDisconnect:
        connected_clients.discard(ws)
    except Exception:
        connected_clients.discard(ws)


dist_dir = Path(__file__).resolve().parent.parent / "frontend" / "dist"
if dist_dir.exists():
    app.mount("/", StaticFiles(directory=str(dist_dir), html=True), name="static")
