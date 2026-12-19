"""Presenter-controlled, isolated simulation. No network devices or wall-clock ticks."""
from copy import deepcopy
from time import perf_counter_ns

from . import topo
from .engine.sim import SimEngine


class StageSim(SimEngine):
    @property
    def uptime_s(self):
        return self.tick / 10


class Stage:
    def __init__(self):
        self.index = 0
        self.sim = StageSim()
        self.frame = self.sim.snapshot().model_dump(mode="json")
        self.frame["stage"] = {"index": 0, "ms": None, "total_ms": 0, "title": "机房运行正常，等待演示",
                               "detail": "按 → 开始第一场 · 9 Gbps 重载", "focus": None}
        self.history = []
        self.total_ns = 0

    def advance(self):
        if self.index >= 25:
            raise ValueError("五场演示已结束")
        scene, phase = divmod(self.index, 5)
        self.scene = scene
        if phase == 0:
            self.sim = StageSim()
            self.total_ns = 0
            self.plan = None
            self.focus = None
            if scene == 2:
                self.sim.apply_command("set_rack_cooling", {"rack": "B3", "airflow_scale": 0.75})
                for _ in range(26):
                    self.sim.step(.1, forecast=False)
        start = perf_counter_ns()
        result = (self.detect, self.locate, self.evaluate, self.apply, self.verify)[phase]()
        elapsed_ns = perf_counter_ns() - start
        self.total_ns += elapsed_ns
        self.index += 1
        result.update(index=self.index, ms=elapsed_ns / 1e6, total_ms=self.total_ns / 1e6, focus=self.focus, plan=self.plan)
        self.history.append(result)
        self.frame = self.sim.snapshot().model_dump(mode="json")
        self.frame["stage"] = result

    def detect(self):
        s = self.sim
        if self.scene < 3:
            rate = 3 if self.scene == 1 else 9
            s.apply_command("inject_ddos", {"intensity_gbps": rate})
            key = "ddos_detected"
        elif self.scene == 3:
            s.apply_command("inject_scan", {})
            key = "scan_detected"
        else:
            s.apply_command("inject_link_failure", {})
            key = "link_los_detected"
        for _ in range(20):
            s.step(.1, forecast=False)
            if s._detect_anomalies(.1)[key]:
                break
        else:
            raise ValueError("尚未检出异常")
        self.before = s.snapshot()
        self.loss = self.before.fabric.loss_pct
        # Center on the alarm's rack before doing device-level correlation.
        alert = next(a for a in self.before.alerts if a.code in ("DDoS_FLOOD", "LATERAL_SCAN", "LINK_DOWN"))
        self.focus = alert.scope.rack or topo.U_MAP[alert.scope.node][0]
        if self.scene == 3:
            return dict(title="发现异常的横向访问", detail=f"A2 柜 18U 失陷主机经 A2 交换机 3 号口横向探测 A3 柜 18U 业务主机 · 速率 {s._obs_host3_kpps:g} kpps")
        if self.scene == 4:
            return dict(title="核心链路中断，业务出现丢包", detail=f"B1 柜 42U 主核心 Spine-1 的 {len(s.link_down)} 条上联接口中断 · 模型丢包 {self.loss:.2f}%")
        return dict(title=["突发流量导致业务丢包", "流量降至 3 Gbps，业务仍有丢包", "清洗柜散热降额，重载再次出现"][self.scene],
                    detail=f"边界入口异常流量 {rate} Gbps · " + ("B3 清洗柜风量降低 25%" if self.scene == 2 else f"A1→A2 模型丢包 {self.loss:.2f}%"))

    def locate(self):
        code = ("DDoS_FLOOD",)*3 + ("LATERAL_SCAN", "LINK_DOWN")
        alert = next(a for a in self.before.alerts if a.code == code[self.scene])
        self.node = next(n for n in self.before.nodes if n.id == alert.scope.node)
        n = self.node
        self.focus = n.rack
        role = "受影响业务主机" if self.scene < 3 else "失陷异常主机" if self.scene == 3 else "故障核心设备"
        return dict(title=f"{role}位于 {n.rack} 机柜第 {n.u}U",
                    detail=f"业务主机 {n.id} · 接入 {n.rack} 柜顶交换机 {n.port.split('eth')[-1]} 号口 ({n.port})" if n.port else f"B1 柜 42U 主核心交换机 {n.id}")

    def evaluate(self):
        s = self.sim
        if self.scene == 3:
            if topo.HOST_PORT[self.node.id][1] != self.node.port or self.node.port == topo.HOST_PORT["host4"][1]:
                raise ValueError("未确认独立端口")
            self.plan = "isolate"
            return dict(title="异常主机与正常业务使用不同端口", detail="只需隔离 A2 交换机 3 号口（18U 失陷主机）· 保留 4 号口同柜 30U 正常主机")
        if self.scene == 4:
            spare = [l for l in self.before.links if "spine2" in (l.a, l.b) and "leaf" in l.id]
            if not spare or any(l.id in s.link_down for l in spare):
                raise ValueError("备用路径不可用")
            self.plan = "reroute"
            return dict(title="备用核心链路可用", detail=f"B2 柜 42U 备用核心 Spine-2 的 {len(spare)} 条汇聚上联接口状态正常")
        fc = s._compute_twin_forecast()
        s._last_forecast = fc
        self.plan = fc.recommended
        if self.plan == "hybrid":
            title = "若转入清洗柜，B3 也会过热"
            metric = f"B3 预测稳态 {fc.scrub.pred_b3_steady_c:.2f}"
        else:
            title = "仅靠本地限流，A2 仍会过热" if self.plan == "scrub" else "本地限流可将 A2 温度控制在红线内"
            metric = f"A2 预测峰值 {fc.meter.pred_a2_peak_c:.2f}"
        return dict(title=title, detail=f"{metric} °C　安全红线 {fc.threshold_c:.1f} °C")

    def apply(self):
        s = self.sim
        if self.plan in ("isolate", "reroute"):
            s.apply_command("micro_isolate" if self.plan == "isolate" else "enable_reroute", {"enabled": True})
        else:
            # Reuse the controller's first eligible decision with the frozen forecast.
            s._auto_ddos_elapsed = s._auto_meter_cooldown = s.uptime_s - (2.6 if self.scene == 2 else 0)
            s._run_auto_pilot(max(0, .4 - s._auto_ddos_elapsed))
        s.step(.1, forecast=False)
        p = s.policies
        active = {"scrub": p.scrub, "meter": p.meter_rate_gbps is not None and not p.hybrid_guard,
                  "hybrid": p.hybrid_guard, "isolate": p.isolate and s._scan_blocked, "reroute": p.reroute}
        if not active[self.plan]:
            raise ValueError("策略与本轮研判不一致")
        self.first = s.snapshot()
        self.start_hits = self.hits()
        title, detail = {
            "scrub": ("异常流量已转入 B3 清洗", f"核心层下发 B3 清洗牵引策略 · 清洗流量 {s._cleaned_gbps:.2f} Gbps"),
            "meter": ("启用本地限流，保留清洗资源", f"A2 交换机下发本地端口限流策略 {p.meter_rate_gbps} Gbps · B3 未启用"),
            "hybrid": ("在 Spine 入口削峰", "限速位置：B4 接入 Spine‑1 / Spine‑2 的入口 · 不牵引到 B3"),
            "isolate": ("已隔离异常端口", "A2 交换机 3 号口下发微隔离阻断策略 · 仅阻断 18U 失陷主机"),
            "reroute": ("业务已切至备用路径", "四台接入交换机下发 Spine-2 备用核心切换策略"),
        }[self.plan]
        return dict(title=title, detail=detail)

    def hits(self):
        return next((f.packet_count for f in self.sim.flows() if f.priority == 400), 0)

    def verify(self):
        s = self.sim
        peaks = {r.id: r.temp_out_c for r in self.first.racks}
        for i in range(300 if self.scene < 3 else 20):
            s.step(.1, forecast=False)
            if self.plan in ("meter", "scrub", "hybrid"):
                s._last_forecast = s._compute_twin_forecast()
                s._run_auto_pilot(.1)
            for rid in ("A2", "B3"):
                peaks[rid] = max(peaks[rid], s._rack_temp_out[rid])
            if self.plan == "isolate":
                s.flows()
        end = s.snapshot()
        loss = end.fabric.loss_pct
        detail = f"模型丢包 {self.loss:.2f}% → {loss:.2f}%"
        if self.plan == "isolate":
            delta = self.hits() - self.start_hits
            other = next(n.drop_pct for n in end.nodes if n.id == "host4")
            ok = delta > 0 and other == 0 and s._scan_blocked
            detail = f"微隔离策略拦截 {delta:,} 包 · 同柜 30U 正常主机业务丢包 {other:.2f}%"
            title = "异常访问已阻断，同柜业务正常"
        elif self.plan == "reroute":
            ok = s.policies.reroute and loss == 0 and any(n.id == "spine2" and n.rx_gbps > 0 for n in end.nodes)
            title = "备用路径已承载业务，丢包归零"
        else:
            peak = max(peaks["A2"], peaks["B3"])
            ok = peak < s.policies.thermal_threshold_c and loss < self.loss
            title = {"meter": "本地限流有效，未动用清洗柜", "scrub": "业务丢包下降，机柜未越温度红线",
                     "hybrid": "复核热安全与业务丢包"}[self.plan]
            detail = f"30 秒内双柜最高 {peak:.2f} °C　" + detail
        return dict(title=title if ok else "验证未通过，请检查本轮数据", detail=detail, passed=ok)

VM_PHASES = (
    ("prepare", "隔离网桥已准备", "没有接入端口"),
    ("baseline", "已确认规则基线", "指定规则尚不存在"),
    ("apply", "防御测试规则已提交", "OVS 已接受下发操作"),
    ("confirm", "已查回确认规则", "OVS 流表中存在对应丢弃规则"),
    ("cleanup", "临时网桥已清理", "查回确认网桥已移除"),
)


def simulation_recording():
    """Finish the run before the presenter can turn a page."""
    frames = [Stage()]
    for _ in range(25):
        current = deepcopy(frames[-1])
        current.advance()
        current.frame["stage"]["source"] = "sim"
        frames.append(current)
    return frames


def judge_playback_order(frames):
    """Put light load first without changing how the snapshots were recorded."""
    ordered = [frames[0], *frames[6:11], *frames[1:6], *frames[11:]]
    if ordered[0].frame["stage"].get("source") != "vm-recorded":
        ordered[0].frame["stage"]["detail"] = "按 → 开始第一场 · 3 Gbps 轻载"
    history = []
    for index, view in enumerate(ordered[1:], start=1):
        view.index = index
        page = view.frame["stage"]
        page["index"] = index
        if index == 1:
            page["title"] = ("3 Gbps 轻载下出现拥塞" if "拥塞" in page["title"]
                             else "3 Gbps 异常流量导致业务丢包")
        history.append(dict(page))
        view.history = list(history)
    return ordered


def vm_recording(result):
    frames = result.get("frames")
    if not isinstance(frames, list) or len(frames) != len(VM_PHASES):
        raise ValueError("虚拟机没有返回完整快照")
    base = Stage()
    base.frame["stage"].update(source="vm", title="虚拟机一轮实测已完成", detail="按 → 回放第一步")
    recording = [base]
    for i, ((step, title, detail), row) in enumerate(zip(VM_PHASES, frames), start=1):
        if not isinstance(row, dict) or row.get("step") != step:
            raise ValueError("虚拟机快照顺序有误")
        ms, total = row.get("ms"), row.get("total_ms")
        if type(ms) not in (float, int) or type(total) not in (float, int) or not 0 <= ms <= total < 30000:
            raise ValueError("虚拟机计时无效")
        if abs(total - recording[-1].total_ns / 1e6 - ms) > 1e-5:
            raise ValueError("虚拟机累计时间与阶段耗时不一致")
        current = deepcopy(recording[-1])
        current.index = i
        current.total_ns = round(total * 1e6)
        evidence = row.get("evidence")
        if not isinstance(evidence, dict):
            raise ValueError("虚拟机快照缺少执行证据")
        frame = {"index": i, "title": title, "detail": detail, "ms": ms, "total_ms": total,
                 "focus": None, "source": "vm", "vm_evidence": evidence, "passed": i == 5}
        current.history.append(frame)
        current.frame["stage"] = frame
        recording.append(current)
    return recording
