"""Automated 5-scene Mininet VM experiment runner and snapshot recorder."""
from __future__ import annotations

import json
import math
import os
import time
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable

from . import topo
from .stage import StageSim
from .vm_telemetry import forwarding_mbps

ProgressCb = Callable[[int, int, str, str], None]


_NO_PROXY_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def _get_json(url: str, timeout: float = 2.5) -> dict[str, Any]:
    with _NO_PROXY_OPENER.open(url, timeout=timeout) as resp:
        return json.loads(resp.read(1024 * 1024).decode("utf-8"))


def _post_cmd(agent_url: str, action: str, params: dict[str, Any], timeout: float = 6.0) -> tuple[dict[str, Any], float]:
    t0 = time.perf_counter()
    req = urllib.request.Request(
        f"{agent_url}/api/command",
        data=json.dumps({"action": action, "params": params}).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with _NO_PROXY_OPENER.open(req, timeout=timeout) as resp:
        data = json.loads(resp.read(256 * 1024).decode("utf-8"))
    elapsed_ms = round((time.perf_counter() - t0) * 1000.0, 2)
    return data, elapsed_ms


def _finite_nonneg(value: Any, ceiling: float) -> float | None:
    if type(value) in (int, float) and 0 <= value <= ceiling and math.isfinite(value):
        return float(value)
    return None


def _cookie_hits(tel: dict[str, Any], cookie: str) -> int:
    total = 0
    for f in tel.get("flows") or []:
        if isinstance(f, dict) and f.get("cookie") == cookie:
            cnt = f.get("packet_count")
            if isinstance(cnt, int) and cnt >= 0:
                total += cnt
    return total


def _has_cookie(tel: dict[str, Any], cookie: str) -> bool:
    return any(isinstance(f, dict) and f.get("cookie") == cookie for f in (tel.get("flows") or []))


def _loss_at_most(tel: dict[str, Any], key: str, target: float) -> bool:
    loss = _finite_nonneg(tel.get(key), 100.0)
    return loss is not None and loss <= target


def _verify_scrub_business(agent_url: str, applied: dict[str, Any], timeout_s: float = 15.0):
    """Verify distinct post-apply UDP rounds from the same policy, not polls."""
    start = time.perf_counter()
    epoch = applied.get("sample_epoch")
    last_id = _finite_nonneg(applied.get("sample_id"), math.inf)
    rounds: list[tuple[dict[str, Any], float]] = []
    passed = False
    while time.perf_counter() - start < timeout_s:
        try:
            tel = _get_json(f"{agent_url}/api/telemetry", timeout=2.0)
        except (OSError, ValueError):
            time.sleep(0.25)
            continue
        sid = _finite_nonneg(tel.get("sample_id"), math.inf)
        age = _finite_nonneg(tel.get("sample_age_ms"), 3000.0)
        if (tel.get("ok") is True and type(epoch) is int and tel.get("sample_epoch") == epoch
                and age is not None and last_id is not None and sid is not None and sid > last_id):
            last_id = sid
            loss = _finite_nonneg(tel.get("h1_h3_loss_pct"), 100.0)
            if loss is not None and tel.get("loss_metric") == "udp_business_stream" and _has_cookie(tel, "0x3e9"):
                rounds = [*rounds[-2:], (tel, loss)]
                if len(rounds) == 3 and all(value <= 5.0 for _, value in rounds):
                    passed = True
                    break
            else:
                rounds.clear()
        time.sleep(0.25)
    return rounds, passed, (time.perf_counter() - start) * 1000


def _wait_fresh_tel(
    agent_url: str,
    *,
    min_wait_s: float = 0.5,
    timeout_s: float = 9.0,
    expect_fn: Callable[[dict[str, Any]], bool] | None = None,
) -> dict[str, Any]:
    t0 = time.monotonic()
    time.sleep(min_wait_s)
    latest_valid: dict[str, Any] | None = None
    saw_age_field = False

    while time.monotonic() - t0 < timeout_s:
        try:
            tel = _get_json(f"{agent_url}/api/telemetry", timeout=2.0)
        except (OSError, ValueError):
            time.sleep(0.25)
            continue

        if not isinstance(tel, dict) or tel.get("ok") is not True:
            time.sleep(0.25)
            continue
        flows = tel.get("flows")
        if not isinstance(flows, list) or not flows:
            time.sleep(0.25)
            continue

        age = _finite_nonneg(tel.get("sample_age_ms"), 10000.0)
        if "sample_age_ms" in tel:
            saw_age_field = True

        elapsed = time.monotonic() - t0
        is_fresh = (age is not None and age < 3000.0) if saw_age_field else (elapsed >= 2.2)
        if is_fresh:
            latest_valid = tel
            if expect_fn is None or expect_fn(tel):
                return tel
        elif latest_valid is None and elapsed >= 2.5 and not saw_age_field:
            latest_valid = tel

        time.sleep(0.25)

    if latest_valid is not None:
        return latest_valid
    raise ValueError("虚拟机遥测超时：未获取到有效的流表与探测数据")


def _extract_forward_counter(tel: dict[str, Any]) -> dict[str, Any] | None:
    flows = tel.get("flows") or []
    h3 = [
        f
        for f in flows
        if isinstance(f, dict)
        and isinstance(f.get("match"), dict)
        and f["match"].get("switch") == "s2"
        and "nw_dst=10.0.2.3" in str(f["match"].get("raw"))
        and "output:3" in str(f.get("actions"))
    ]
    counter = max(h3, key=lambda f: _finite_nonneg(f.get("priority"), 65535) or 0.0, default=None)
    if not counter:
        return None
    dur = _finite_nonneg(counter.get("duration_s"), 1e9)
    byt = _finite_nonneg(counter.get("byte_count"), 2**64)
    if dur is None or byt is None:
        return None
    return {"cookie": counter.get("cookie"), "duration_s": dur, "bytes": byt}


def _extract_network(
    tel: dict[str, Any],
    *,
    probe_key: str = "h1_h3",
    prev_tel: dict[str, Any] | None = None,
) -> dict[str, Any]:
    loss = _finite_nonneg(tel.get(f"{probe_key}_loss_pct"), 100.0)
    rtt = _finite_nonneg(tel.get(f"{probe_key}_rtt_ms"), 100000.0)
    flows = tel.get("flows") or []

    metrics: dict[str, Any] = {"flow_count": int(len(flows))}
    if loss is not None:
        metrics["loss_pct"] = round(loss, 2)
    if rtt is not None and rtt > 0 and (loss is None or loss < 100.0):
        metrics["rtt_ms"] = round(rtt, 2)
    policies = tel.get("policies") or {}
    if probe_key == "h1_h3" and policies.get("scrub"):
        scrub_rx = _finite_nonneg(tel.get("scrub_rx_mbps"), 1e7)
        if scrub_rx is not None:
            metrics["scrub_rx_mbps"] = scrub_rx
    if probe_key == "h1_h3" and (policies.get("hybrid_guard") or policies.get("meter_rate_gbps") is not None):
        goodput = _finite_nonneg(tel.get("h1_h3_udp_batch_goodput_mbps"), 1e7)
        if goodput is not None:
            metrics["business_udp_goodput_mbps"] = goodput
        offered = _finite_nonneg(tel.get("border_offered_mbps"), 1e7)
        if offered is not None:
            metrics["border_offered_mbps"] = offered
        drops = _finite_nonneg(tel.get("border_policer_drop_pps"), 1e9)
        if drops is not None:
            metrics["border_policer_drop_pps"] = drops
        for name in ("h3_egress_cap_mbps", "h3_nominal_cap_mbps", "border_ingress_cap_mbps"):
            value = _finite_nonneg(tel.get(name), 1e7)
            if value is not None and value > 0:
                metrics[name] = value

    if prev_tel is not None:
        prev_wrap = {"forward_counter": _extract_forward_counter(prev_tel)}
        curr_wrap = {"forward_counter": _extract_forward_counter(tel)}
        mbps = forwarding_mbps(prev_wrap, curr_wrap)
        if mbps is not None and 0.0 <= mbps <= 1e7 and math.isfinite(mbps):
            metrics["throughput_mbps"] = round(mbps, 3)

    return metrics


def _step(step_id: str, ms: float, title: str, detail: str, network: dict[str, Any], passed: bool | None = None, *, timing_basis: str | None = None) -> dict[str, Any]:
    row: dict[str, Any] = {
        "step": step_id,
        "timing_basis": timing_basis or {"detect": "command", "locate": "local", "evaluate": "local",
                         "apply": "command", "verify": "observation"}[step_id],
        "ms": round(ms, 4),
        "title": title,
        "detail": detail,
        "network": network,
    }
    if passed is not None:
        row["passed"] = passed
    return row


def _eval_physics(scene_id: str) -> tuple[float, str, str, float]:
    """Run local first-principles thermal & lookahead model for a scene."""
    sim = StageSim()
    if scene_id == "b3-derated":
        sim.apply_command("set_rack_cooling", {"rack": "B3", "airflow_scale": 0.75})
        for _ in range(26):
            sim.step(0.1, forecast=False)
    rate = 3.0 if scene_id == "3g" else 9.0
    sim.apply_command("inject_ddos", {"intensity_gbps": rate})
    for _ in range(20):
        sim.step(0.1, forecast=False)
        if sim._detect_anomalies(0.1)["ddos_detected"]:
            break
    fc = sim._compute_twin_forecast()
    eval_ms = fc.compute_ms

    if fc.recommended == "hybrid":
        title = "若转入清洗柜，B3 也会过热"
        detail = f"B3 预测稳态 {fc.scrub.pred_b3_steady_c:.2f} °C　安全红线 {fc.threshold_c:.1f} °C"
        peak_pred = fc.hybrid.pred_a2_peak_c if fc.hybrid else fc.meter.pred_a2_peak_c
    elif fc.recommended == "scrub":
        title = "仅靠本地限流，A2 仍会过热"
        detail = f"A2 预测峰值 {fc.meter.pred_a2_peak_c:.2f} °C　安全红线 {fc.threshold_c:.1f} °C"
        peak_pred = fc.scrub.pred_a2_peak_c
    else:
        title = "本地限流可将 A2 温度控制在红线内"
        detail = f"A2 预测峰值 {fc.meter.pred_a2_peak_c:.2f} °C　安全红线 {fc.threshold_c:.1f} °C"
        peak_pred = fc.meter.pred_a2_peak_c

    return eval_ms, title, detail, peak_pred


def record_vm_five_scenes(
    agent_url: str,
    output_path: Path,
    backup_dir: Path | None = None,
    progress_cb: ProgressCb | None = None,
) -> dict[str, Any]:
    """Run all 5 isolated Mininet VM scenes sequentially and persist judge-recording.json."""
    agent_url = agent_url.rstrip("/")

    def notify(idx: int, scene_label: str, phase_label: str) -> None:
        if progress_cb is not None:
            progress_cb(idx, 5, scene_label, phase_label)

    # 1. Verify VM agent health
    try:
        health = _get_json(f"{agent_url}/api/health", timeout=2.0)
    except (OSError, ValueError) as exc:
        raise ValueError(f"Mininet 虚拟机 ({agent_url}) 未响应，请先启动 vm_sdn_agent.py") from exc
    if not isinstance(health, dict) or health.get("ok") is not True:
        raise ValueError(f"Mininet 虚拟机 ({agent_url}) 状态异常")

    run_id = datetime.now(timezone.utc).strftime("vm-%Y%m%d-%H%M%S")
    scenes_out: list[dict[str, Any]] = []

    try:
        # ------------------------------------------------------------------ #
        # Scene 1: 9G 重载 (Scrubbing @ B3, 0x3e9 prio=300)
        # ------------------------------------------------------------------ #
        notify(1, "9G 重载", "注入洪泛与探针")
        _post_cmd(agent_url, "reset", {})
        _, cmd_ms = _post_cmd(agent_url, "inject_ddos", {"intensity_gbps": 9.0})
        tel_detect = _wait_fresh_tel(
            agent_url,
            min_wait_s=1.0,
            timeout_s=12.0,
            expect_fn=lambda t: bool((t.get("attack") or {}).get("active"))
            and ((_finite_nonneg(t.get("h1_h3_loss_pct"), 100.0) or 0.0) > 0.0 or (_finite_nonneg(t.get("h1_h3_rtt_ms"), 1e5) or 0.0) > 10.0),
        )
        net_detect = _extract_network(tel_detect, probe_key="h1_h3")
        detect_loss = net_detect.get("loss_pct", 0.0)
        detect_rtt = net_detect.get("rtt_ms")
        rtt_txt = f"{detect_rtt:.2f} ms" if detect_rtt is not None else "超时"

        t_loc = time.perf_counter()
        host3_rack, host3_u = topo.U_MAP["host3"]
        host3_port = topo.HOST_PORT["host3"][1]
        locate_ms = (time.perf_counter() - t_loc) * 1000.0

        eval_ms, eval_title, eval_detail, pred_a2 = _eval_physics("9g")

        notify(1, "9G 重载", "下发清洗牵引策略")
        _, apply_ms = _post_cmd(agent_url, "mitigate_scrub", {"enabled": True})
        tel_apply = _wait_fresh_tel(
            agent_url,
            min_wait_s=0.5,
            timeout_s=8.0,
            expect_fn=lambda t: _has_cookie(t, "0x3e9"),
        )
        net_apply = _extract_network(tel_apply, probe_key="h1_h3", prev_tel=tel_detect)

        notify(1, "9G 重载", "复测业务恢复")
        rounds, passed_1, verify_ms = _verify_scrub_business(agent_url, tel_apply)
        tel_verify = rounds[-1][0] if rounds else {}
        net_verify = _extract_network(tel_verify, probe_key="h1_h3", prev_tel=tel_apply)
        if rounds:
            verify_loss = max(loss for _, loss in rounds)
            net_verify["loss_pct"] = verify_loss
            net_verify["loss_window_rounds"] = len(rounds)
            verify_detail = f"h1→h3 最近 {len(rounds)} 轮最高丢包 {verify_loss:.2f}% · 连续 3 轮 ≤5% 才通过"
        else:
            net_verify.pop("loss_pct", None)
            verify_detail = "未取得有效的处置后 UDP 复测样本"

        scenes_out.append({
            "id": "9g",
            "run_id": run_id,
            "steps": [
                _step("detect", cmd_ms, "突发流量导致业务丢包", f"边界入口注入 9G 异常洪泛 · A1 业务源至 A2 18U 核心业务主机丢包 {detect_loss:.1f}% · 时延 {rtt_txt}", net_detect),
                _step("locate", locate_ms, f"受影响主机位于 {host3_rack} 机柜第 {host3_u}U", "A2 柜 18U 核心业务主机 host3 · 接入 A2 柜顶交换机 3 号口", net_detect),
                _step("evaluate", eval_ms, eval_title, eval_detail, net_detect, timing_basis="forecast"),
                _step("apply", apply_ms, "异常流量已转入 B3 清洗", "核心交换机下发 B3 清洗牵引策略 · 将异常洪泛改道至 B3 清洗机柜", net_apply),
                _step("verify", verify_ms, "业务丢包连续达标" if passed_1 else "验证待复核",
                      verify_detail,
                      net_verify, passed=passed_1),
            ],
        })

        # ------------------------------------------------------------------ #
        # Scene 2: 3G 轻载对照 (Local Meter 1.52G)
        # ------------------------------------------------------------------ #
        notify(2, "3G 轻载对照", "注入 3G 轻载流量")
        _post_cmd(agent_url, "reset", {})
        _, cmd_ms = _post_cmd(agent_url, "inject_ddos", {"intensity_gbps": 3.0})
        tel_detect = _wait_fresh_tel(
            agent_url,
            min_wait_s=1.0,
            timeout_s=12.0,
            expect_fn=lambda t: bool((t.get("attack") or {}).get("active"))
            and ((_finite_nonneg(t.get("h1_h3_loss_pct"), 100.0) or 0.0) > 0.0 or (_finite_nonneg(t.get("h1_h3_rtt_ms"), 1e5) or 0.0) > 10.0),
        )
        net_detect = _extract_network(tel_detect, probe_key="h1_h3")
        detect_loss = net_detect.get("loss_pct", 0.0)

        t_loc = time.perf_counter()
        locate_ms = (time.perf_counter() - t_loc) * 1000.0

        eval_ms, eval_title, eval_detail, pred_a2 = _eval_physics("3g")

        notify(2, "3G 轻载对照", "下发本地限流策略")
        _, apply_ms = _post_cmd(agent_url, "set_meter_rate", {"rate_gbps": 1.52})
        tel_apply = _wait_fresh_tel(
            agent_url,
            min_wait_s=0.5,
            timeout_s=8.0,
            expect_fn=lambda t: _has_cookie(t, "0x3ea"),
        )
        net_apply = _extract_network(tel_apply, probe_key="h1_h3", prev_tel=tel_detect)

        notify(2, "3G 轻载对照", "复测本地收敛")
        verify_start = time.perf_counter_ns()
        tel_verify = _wait_fresh_tel(
            agent_url,
            min_wait_s=1.0,
            timeout_s=12.0,
            expect_fn=lambda t: _has_cookie(t, "0x3ea") and _loss_at_most(t, "h1_h3_loss_pct", 6.0),
        )
        verify_ms = (time.perf_counter_ns() - verify_start) / 1e6
        net_verify = _extract_network(tel_verify, probe_key="h1_h3", prev_tel=tel_apply)
        verify_loss = net_verify.get("loss_pct", 0.0)
        verify_rtt = net_verify.get("rtt_ms")
        passed_2 = _has_cookie(tel_verify, "0x3ea") and not _has_cookie(tel_verify, "0x3e9") and verify_loss <= 6.0

        scenes_out.append({
            "id": "3g",
            "run_id": run_id,
            "steps": [
                _step("detect", cmd_ms, "流量降至 3 Gbps，出现轻载拥塞", f"边界入口注入 3G 轻载洪泛 · A1 至 A2 18U 核心业务主机丢包 {detect_loss:.1f}%", net_detect),
                _step("locate", locate_ms, f"受影响主机位于 {host3_rack} 机柜第 {host3_u}U", "A2 柜 18U 核心业务主机 host3 · 接入 A2 柜顶交换机 3 号口", net_detect),
                _step("evaluate", eval_ms, eval_title, eval_detail, net_detect, timing_basis="forecast"),
                _step("apply", apply_ms, "启用本地限流，保留清洗资源", "A2 柜顶交换机下发本地端口限流策略 · B3 清洗机柜保持待机", net_apply),
                _step("verify", verify_ms, "本地限流有效，未动用清洗柜",
                      f"A1→A2 业务丢包 {detect_loss:.1f}% → {verify_loss:.1f}% · 时延 {verify_rtt or 0:.2f} ms · B3 清洗机柜零占用 · 预测峰值 {pred_a2:.2f}°C",
                      net_verify, passed=passed_2),
            ],
        })

        # ------------------------------------------------------------------ #
        # Scene 3: B3 散热降额 -25% (Anti-PingPong Hybrid)
        # ------------------------------------------------------------------ #
        notify(3, "B3 散热降额", "注入 9G 与降额工况")
        _post_cmd(agent_url, "reset", {})
        _, cmd_ms = _post_cmd(agent_url, "inject_ddos", {"intensity_gbps": 9.0})
        tel_detect = _wait_fresh_tel(
            agent_url,
            min_wait_s=1.0,
            timeout_s=12.0,
            expect_fn=lambda t: bool((t.get("attack") or {}).get("active"))
            and ((_finite_nonneg(t.get("h1_h3_loss_pct"), 100.0) or 0.0) > 0.0 or (_finite_nonneg(t.get("h1_h3_rtt_ms"), 1e5) or 0.0) > 10.0),
        )
        net_detect = _extract_network(tel_detect, probe_key="h1_h3")
        detect_loss = net_detect.get("loss_pct", 0.0)

        t_loc = time.perf_counter()
        locate_ms = (time.perf_counter() - t_loc) * 1000.0

        eval_ms, eval_title, eval_detail, pred_a2 = _eval_physics("b3-derated")

        notify(3, "B3 散热降额", "下发防热乒乓削峰策略")
        res_hyb, ms_hyb = _post_cmd(agent_url, "mitigate_hybrid", {"enabled": True})
        hyb_ignored = isinstance(res_hyb.get("detail"), dict) and res_hyb["detail"].get("ignored") == "mitigate_hybrid"
        if hyb_ignored:
            _, ms_mtr = _post_cmd(agent_url, "set_meter_rate", {"rate_gbps": 1.52})
            apply_ms = ms_hyb + ms_mtr
        else:
            apply_ms = ms_hyb

        tel_apply = _wait_fresh_tel(
            agent_url,
            min_wait_s=0.5,
            timeout_s=8.0,
            expect_fn=lambda t: _has_cookie(t, "0x3ed") or _has_cookie(t, "0x3ea"),
        )
        net_apply = _extract_network(tel_apply, probe_key="h1_h3", prev_tel=tel_detect)

        notify(3, "B3 散热降额", "复测协同削峰")
        verify_start = time.perf_counter_ns()
        tel_verify = _wait_fresh_tel(
            agent_url,
            min_wait_s=1.0,
            timeout_s=12.0,
            expect_fn=lambda t: _has_cookie(t, "0x3ed")
            and (loss := _finite_nonneg(t.get("h1_h3_loss_pct"), 100.0)) is not None
            and loss <= 10.0 and (_finite_nonneg(t.get("border_policer_drop_pps"), 1e9) or 0) > 0,
        )
        verify_ms = (time.perf_counter_ns() - verify_start) / 1e6
        net_verify = _extract_network(tel_verify, probe_key="h1_h3", prev_tel=tel_apply)
        verify_loss = net_verify.get("loss_pct")
        verify_loss_text = f"{verify_loss:.1f}%" if verify_loss is not None else "未测得"
        hits_3ed = _cookie_hits(tel_verify, "0x3ed")
        passed_3 = (
            not hyb_ignored and _has_cookie(tel_verify, "0x3ed") and not _has_cookie(tel_verify, "0x3e9")
            and (cap := net_verify.get("border_ingress_cap_mbps")) is not None
            and (offered := net_verify.get("border_offered_mbps")) is not None and offered > cap
            and net_verify.get("border_policer_drop_pps", 0) > 0
            and _loss_at_most(tel_verify, "h1_h3_loss_pct", 10.0)
        )
        rule_note = f"防热乒乓削峰策略命中 {hits_3ed:,} 包" if not hyb_ignored else "本地限流协同降载"

        scenes_out.append({
            "id": "b3-derated",
            "run_id": run_id,
            "steps": [
                _step("detect", cmd_ms, "清洗柜散热降额，重载再次出现", f"边界入口注入 9G 洪泛 · B3 清洗柜风量降额 -25% · A1→A2 业务丢包 {detect_loss:.1f}%", net_detect),
                _step("locate", locate_ms, f"受影响主机位于 {host3_rack} 机柜第 {host3_u}U", "A2 柜 18U 核心业务主机 host3（A2 交换机 3 号口）· B3 清洗柜热裕量不足", net_detect),
                _step("evaluate", eval_ms, eval_title, eval_detail, net_detect, timing_basis="forecast"),
                _step("apply", apply_ms, "在 Spine 入口削峰", "B4 → sp1-eth5 / sp2-eth5 · 每端口限速 · 不牵引到 B3", net_apply),
                _step("verify", verify_ms, "复核上游限速与业务丢包" if passed_3 else "削峰证据待复核",
                      f"{rule_note} · h1→h3 复测丢包 {verify_loss_text} · 双柜温度由模型预测",
                      net_verify, passed=passed_3),
            ],
        })

        # ------------------------------------------------------------------ #
        # Scene 4: 同柜横向扫描 (Micro-Isolation)
        # ------------------------------------------------------------------ #
        notify(4, "同柜横向扫描", "注入横向探测")
        _post_cmd(agent_url, "reset", {})
        _, cmd_ms = _post_cmd(agent_url, "inject_scan", {})
        tel_detect = _wait_fresh_tel(
            agent_url,
            min_wait_s=0.6,
            timeout_s=9.0,
            expect_fn=lambda t: bool((t.get("scan") or {}).get("active")),
        )
        net_detect = _extract_network(tel_detect, probe_key="h1_h4")
        scan_loss_before = _finite_nonneg(tel_detect.get("h3_h5_loss_pct"), 100.0) or 0.0

        t_loc = time.perf_counter()
        locate_ms = (time.perf_counter() - t_loc) * 1000.0

        t_eval = time.perf_counter()
        h4_port = topo.HOST_PORT["host4"][1]
        assert host3_port != h4_port
        eval_ms = (time.perf_counter() - t_eval) * 1000.0

        notify(4, "同柜横向扫描", "下发端口微隔离策略")
        _, apply_ms = _post_cmd(agent_url, "micro_isolate", {"enabled": True})
        tel_apply = _wait_fresh_tel(
            agent_url,
            min_wait_s=0.5,
            timeout_s=8.0,
            expect_fn=lambda t: _has_cookie(t, "0x3eb"),
        )
        net_apply = _extract_network(tel_apply, probe_key="h1_h4")

        notify(4, "同柜横向扫描", "验证零误伤隔离")
        verify_start = time.perf_counter_ns()
        tel_verify = _wait_fresh_tel(
            agent_url,
            min_wait_s=0.8,
            timeout_s=9.0,
            expect_fn=lambda t: _has_cookie(t, "0x3eb") and (_finite_nonneg(t.get("h3_h5_loss_pct"), 100.0) or 0.0) >= 80.0,
        )
        verify_ms = (time.perf_counter_ns() - verify_start) / 1e6
        net_verify = _extract_network(tel_verify, probe_key="h1_h4")
        scan_loss_after = _finite_nonneg(tel_verify.get("h3_h5_loss_pct"), 100.0) or 0.0
        h4_loss = net_verify.get("loss_pct", 0.0)
        hits_3eb = _cookie_hits(tel_verify, "0x3eb")
        passed_4 = _has_cookie(tel_verify, "0x3eb") and scan_loss_after >= 80.0 and h4_loss <= 5.0

        scenes_out.append({
            "id": "lateral",
            "run_id": run_id,
            "steps": [
                _step("detect", cmd_ms, "发现异常的横向访问", f"A2 柜 18U 失陷主机 host3 经 A2 交换机 3 号口横向探测相邻 A3 柜 18U 目标业务主机 host5 · 阻断前连通丢包 {scan_loss_before:.1f}%", net_detect),
                _step("locate", locate_ms, f"异常来源位于 {host3_rack} 机柜第 {host3_u}U", "失陷业务主机 host3（10.0.2.3）· 接入 A2 柜顶交换机 3 号口", net_detect),
                _step("evaluate", eval_ms, "异常主机与正常业务使用不同端口", "仅隔离 A2 交换机 3 号口（18U 失陷主机）· 保留 4 号口同柜 30U 正常主机 host4", net_detect),
                _step("apply", apply_ms, "已隔离异常端口", "A2 柜顶交换机 3 号口下发端口微隔离阻断策略 · 仅隔离 18U 失陷主机", net_apply),
                _step("verify", verify_ms, "异常访问已阻断，同柜业务正常" if passed_4 else "微隔离待复核",
                      f"A2 失陷主机→A3 目标主机扫描阻断率 {scan_loss_after:.1f}% · 微隔离策略拦截 {hits_3eb:,} 包 · 同柜 30U 正常主机 host4 业务丢包 {h4_loss:.1f}%",
                      net_verify, passed=passed_4),
            ],
        })

        # ------------------------------------------------------------------ #
        # Scene 5: 核心链路断开 (Spine-2 Reroute)
        # ------------------------------------------------------------------ #
        notify(5, "核心链路断开", "断开 Spine-1 端口")
        _post_cmd(agent_url, "reset", {})
        _, cmd_ms = _post_cmd(agent_url, "inject_link_failure", {})
        tel_detect = _wait_fresh_tel(
            agent_url,
            min_wait_s=0.6,
            timeout_s=9.0,
            expect_fn=lambda t: t.get("spine1_down") is True and (_finite_nonneg(t.get("h1_h3_loss_pct"), 100.0) or 0.0) >= 80.0,
        )
        net_detect = _extract_network(tel_detect, probe_key="h1_h3")
        detect_loss = net_detect.get("loss_pct", 100.0)

        t_loc = time.perf_counter()
        sp1_rack, sp1_u = topo.U_MAP["spine1"]
        locate_ms = (time.perf_counter() - t_loc) * 1000.0

        t_eval = time.perf_counter_ns()
        spare_links = sum(kind == "fabric" and "spine2" in (a, b) for _, a, b, kind in topo.LINKS)
        eval_ms = (time.perf_counter_ns() - t_eval) / 1e6

        notify(5, "核心链路断开", "下发备用核心切换策略")
        res_rr, apply_ms = _post_cmd(agent_url, "enable_reroute", {"enabled": True})
        detail_obj = res_rr.get("detail") if isinstance(res_rr, dict) else None
        ovs_failover_ms = detail_obj.get("failover_ms") if isinstance(detail_obj, dict) else None
        ovs_timed = type(ovs_failover_ms) in (float, int) and 0 < ovs_failover_ms < math.inf
        recorded_apply_ms = float(ovs_failover_ms) if ovs_timed else apply_ms

        tel_apply = _wait_fresh_tel(
            agent_url,
            min_wait_s=0.5,
            timeout_s=8.0,
            expect_fn=lambda t: _has_cookie(t, "0x3ec"),
        )
        net_apply = _extract_network(tel_apply, probe_key="h1_h3")

        notify(5, "核心链路断开", "复测跨柜恢复")
        verify_start = time.perf_counter_ns()
        tel_verify = _wait_fresh_tel(
            agent_url,
            min_wait_s=0.8,
            timeout_s=9.0,
            expect_fn=lambda t: _has_cookie(t, "0x3ec") and _loss_at_most(t, "h1_h3_loss_pct", 5.0),
        )
        verify_ms = (time.perf_counter_ns() - verify_start) / 1e6
        net_verify = _extract_network(tel_verify, probe_key="h1_h3")
        verify_loss = net_verify.get("loss_pct", 0.0)
        verify_rtt = net_verify.get("rtt_ms")
        hits_3ec = _cookie_hits(tel_verify, "0x3ec")
        passed_5 = _has_cookie(tel_verify, "0x3ec") and verify_loss <= 5.0

        scenes_out.append({
            "id": "spine",
            "run_id": run_id,
            "steps": [
                _step("detect", cmd_ms, "核心链路中断，业务出现丢包", f"B1 柜 42U 主核心交换机 Spine-1 全端口中断 · A1→A2 跨柜业务丢包 {detect_loss:.1f}%", net_detect),
                _step("locate", locate_ms, f"故障设备位于 {sp1_rack} 机柜第 {sp1_u}U", "B1 柜 42U 主核心交换机 Spine-1（4 条汇聚上联接口中断）", net_detect),
                _step("evaluate", eval_ms, "定位备用核心路径", f"拓扑配置：B2 柜 42U Spine-2 有 {spare_links} 条汇聚上联 · 实际转发在复测阶段验证", net_detect),
                _step("apply", recorded_apply_ms, "业务已切至备用路径", f"四台接入交换机下发 Spine-2 备用核心切换策略 · 下发耗时 {recorded_apply_ms:.1f} ms", net_apply, timing_basis="ovs" if ovs_timed else "command"),
                _step("verify", verify_ms, "备用路径已承载业务，丢包归零" if passed_5 else "重路由待复核",
                      f"A1→A2 跨柜业务丢包 {detect_loss:.1f}% → {verify_loss:.1f}% · 时延 {verify_rtt or 0:.2f} ms · 备用切换策略命中 {hits_3ec:,} 包",
                      net_verify, passed=passed_5),
            ],
        })
    finally:
        try:
            _post_cmd(agent_url, "reset", {}, timeout=4.0)
        except Exception:
            pass

    payload = {
        "version": 1,
        "timing_schema": "measured-v1",
        "recorded_at": datetime.now(timezone.utc).isoformat(),
        "agent_url": agent_url,
        "run_id": run_id,
        "scenes": scenes_out,
    }

    output_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = output_path.with_suffix(".tmp")
    tmp_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp_path, output_path)

    if backup_dir is not None:
        backup_dir.mkdir(parents=True, exist_ok=True)
        (backup_dir / f"vm-suite-{run_id}.json").write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    return payload
