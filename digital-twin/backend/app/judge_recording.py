"""Load pre-recorded observations, with no VM requests or control commands."""
import json
import math
from pathlib import Path

from .stage import simulation_recording

SCENES = ("9g", "3g", "b3-derated", "lateral", "spine")
STEPS = ("detect", "locate", "evaluate", "apply", "verify")
TIMING_BASES = {"command", "local", "forecast", "observation", "ovs"}
METRICS = {"loss_pct": 100, "rtt_ms": 1e5, "throughput_mbps": 1e7, "flow_count": 1e6}
METRICS["loss_window_rounds"] = 3
METRICS["scrub_rx_mbps"] = 1e7
METRICS["border_policer_drop_pps"] = 1e9
METRICS.update(dict.fromkeys(("business_udp_goodput_mbps", "h3_egress_cap_mbps",
                             "h3_nominal_cap_mbps", "border_ingress_cap_mbps", "border_offered_mbps",
                             "hybrid_egress_recommendation_mbps"), 1e7))


def load_judge_recording(path: Path):
    raw = json.loads(path.read_text())
    if not isinstance(raw, dict) or raw.get("version") != 1:
        raise ValueError("答辩快照版本无效")
    scenes = raw.get("scenes")
    if not isinstance(scenes, list) or len(scenes) != len(SCENES):
        raise ValueError("答辩快照必须包含五个场景")
    frames = simulation_recording()
    frames[0].frame["stage"].update(
        source="vm-recorded", title="答辩快照已就绪", detail="按 → 开始回放；网络读数来自 Mininet 虚拟机实测快照，温度与前瞻由物理模型实时耦合计算。"
    )
    history = []
    measured = raw.get("timing_schema") == "measured-v1"
    for i, (scene, scene_id) in enumerate(zip(scenes, SCENES)):
        if not isinstance(scene, dict) or scene.get("id") != scene_id:
            raise ValueError(f"场景顺序错误：需要 {scene_id}")
        run_id = scene.get("run_id")
        steps = scene.get("steps")
        if not isinstance(run_id, str) or not run_id.strip() or len(run_id) > 120:
            raise ValueError(f"{scene_id} 缺少本轮记录编号")
        if not isinstance(steps, list) or len(steps) != len(STEPS):
            raise ValueError(f"{scene_id} 必须包含五个阶段")
        total = 0
        for j, (row, step_id) in enumerate(zip(steps, STEPS)):
            if not isinstance(row, dict) or row.get("step") != step_id:
                raise ValueError(f"{scene_id} 的阶段顺序错误")
            ms = row.get("ms")
            if type(ms) not in (float, int) or not 0 <= ms <= 1e7 or not math.isfinite(ms):
                raise ValueError(f"{scene_id}/{step_id} 缺少有效阶段耗时")
            timing_basis = row.get("timing_basis") if measured else None
            if measured and (not isinstance(timing_basis, str) or timing_basis not in TIMING_BASES):
                raise ValueError(f"{scene_id}/{step_id} 缺少有效计时口径")
            metrics = row.get("network")
            if not isinstance(metrics, dict) or not metrics or set(metrics) - METRICS.keys():
                raise ValueError(f"{scene_id}/{step_id} 缺少网络观测")
            for name, value in metrics.items():
                if type(value) not in (int, float) or not 0 <= value <= METRICS[name] or not math.isfinite(value):
                    raise ValueError(f"{scene_id}/{step_id} 的 {name} 不合法")
                if name == "flow_count" and type(value) is not int:
                    raise ValueError("流表条数必须为整数")
                if name == "loss_window_rounds" and (type(value) is not int or value < 1):
                    raise ValueError("丢包统计轮数无效")
            for key in ("title", "detail"):
                if not isinstance(row.get(key), str) or not row[key].strip() or len(row[key]) > 220:
                    raise ValueError(f"{scene_id}/{step_id} 缺少有效标题或说明")
            total += ms
            view = frames[i * 5 + j + 1]
            saved = view.frame["stage"]
            if isinstance(row.get("passed"), bool):
                saved["passed"] = row["passed"]
            else:
                saved.pop("passed", None)
            saved.update(source="vm-recorded", ms=ms if measured else None,
                         total_ms=total if measured else 0, timing_basis=timing_basis,
                         title=row["title"], detail=row["detail"],
                         recorded_network=metrics, recorded_run=run_id)
            if scene_id == "b3-derated" and step_id == "apply" and "h3_egress_cap_mbps" not in metrics:
                saved.update(title="协同削峰策略已下发",
                             detail="旧快照未记录端口限速")
            if scene_id == "b3-derated" and step_id == "verify" and "h3_egress_cap_mbps" not in metrics:
                saved.update(title="复核出口容量与业务交付",
                             detail="丢包率以本轮快照为准")
            if scene_id == "b3-derated" and step_id == "verify" and "border_policer_drop_pps" not in metrics:
                saved.update(passed=False, title="削峰证据待复核",
                             detail="该快照未记录两个 Spine 入口的丢弃量；业务丢包仍按原读数展示")
            history.append(dict(saved))
            view.history = list(history)
    return frames
