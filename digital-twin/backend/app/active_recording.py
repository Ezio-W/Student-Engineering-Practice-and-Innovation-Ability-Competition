"""Capture evidence for an already-running VM scenario; never start one."""
import asyncio
import time
from copy import deepcopy

from .stage import Stage
from .vm_telemetry import forwarding_mbps, read_vm_network

RULES = {
    "异常流量": {"0x3ea": "本地限流", "0x3e9": "B3 清洗", "0x3ed": "协同削峰"},
    "扫描告警": {"0x3eb": "端口隔离"},
    "链路故障": {"0x3ec": "备用路径"},
}
FOCUS = {"异常流量": "A2", "扫描告警": "A2", "链路故障": "B1"}


async def capture_active_recording(agent_url, model_frame):
    async def read():
        data = await asyncio.to_thread(read_vm_network, agent_url)
        age = data.get("sample_age_ms")
        return data, time.monotonic() - age / 1000 if age is not None else None

    first, t0 = await read()
    if t0 is None:
        raise ValueError("未收到有效的虚拟机探测")
    scene = first["scenario"]
    if scene not in RULES:
        raise ValueError("虚拟机当前没有正在运行的演示场景")
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        await asyncio.sleep(.35)
        end, t1 = await read()
        if t1 is None or t1 <= t0 + .15:
            continue
        if (scene, first["configured_gbps"]) != (end["scenario"], end["configured_gbps"]):
            raise ValueError("录制期间场景已切换，请重试")
        break
    else:
        raise ValueError("未收到第二次探测，请稍候重试")

    interval = (t1 - t0) * 1000
    end["forward_mbps"] = forwarding_mbps(first, end)
    installed = [label for cookie, label in RULES[scene].items() if cookie in end["rules"]]
    setting = first["configured_gbps"]
    title = f"{scene} · {setting:g} Gbps 设定档位" if setting is not None else scene
    steps = [
        ("现场工况", title, "虚拟机已报告当前工况。", first),
        ("探测路径", first["probe_path"], "此路径的探测结果来自虚拟机。", first),
        ("规则查回", "已查回：" + "、".join(installed) if installed else "未查到对应处置规则",
         "这里显示已查回的规则，不代表处置生效或下发耗时。", end),
        ("业务复测", "第二次网络探测", "读数来自同一场景的复测，不是处置前后对比。", end),
    ]
    history = []
    views = []
    labels = [row[0] for row in steps]
    for i in range(len(steps) + 1):
        view = Stage()
        view.index = i
        view.frame = deepcopy(model_frame)
        page = {"source": "vm-live", "index": i, "step_count": len(steps),
                "recorded_labels": labels, "focus": FOCUS[scene] if i else None,
                "ms": interval if i == len(steps) else None,
                "total_ms": interval if i >= 3 else 0}
        if i:
            _, page["title"], page["detail"], sample = steps[i - 1]
            page["vm_network"] = {k: v for k, v in sample.items() if k != "forward_counter"}
            history.append(page)
        else:
            page.update(title=title + " · 记录已就绪", detail="按 → 回放这轮虚拟机记录。")
        view.frame["stage"] = page
        view.history = list(history)
        views.append(view)
    return views
