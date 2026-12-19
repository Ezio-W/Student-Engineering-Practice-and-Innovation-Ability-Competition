import { StageNumber } from "./StageNumber";
import { useEffect, useRef, useState } from "react";
import { LookaheadPanel } from "./LookaheadPanel";
import { ChevronLeft, Check, ChevronRight, RotateCcw, X, Timer, Tablet } from "lucide-react";
import type { SystemSnapshot, StageFrame, ViewMode } from "../types/protocol";
import { DataCenterScene } from "./DataCenterScene";
import { StageMeasurements } from "./StageMeasurements";
import { responseKind, type ResponseKind } from "./ResponseTradeoff";
import "./guided.css";

const views: [ViewMode, string][] = [["physical", "物理"], ["xray", "逻辑"], ["thermal", "热力"]];

function autoView(scene: number, phase: number): ViewMode {
  if (phase <= 0) return "physical";
  if (scene < 3 && (phase === 2 || phase === 4)) return "thermal";
  return "xray";
}

const scenes = ["3G 轻载", "9G 重载", "B3 散热降额", "同柜横向扫描", "核心链路断开"];
const phases = ["发现异常", "精准定位", "策略研判", "执行处置", "效果验证"];

export function useStageControl(frame: StageFrame | undefined, connected: boolean) {
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [progress, setProgress] = useState("");
  const [hasRecording, setHasRecording] = useState(false);
  type Action = "start" | "restart" | "exit" | "handoff" | "previous" | "next" | "record-vm" | "record-vm-suite";
  const lock = useRef(false);
  const revision = useRef(frame?.rev ?? -1);
  const queue = useRef<Action[]>([]);
  useEffect(() => {
    if (!lock.current) revision.current = frame?.rev ?? -1;
  }, [frame?.rev]);

  const refreshStatus = async () => {
    try {
      const r = await fetch("/api/stage/status", { cache: "no-store" });
      if (!r.ok) return;
      const st = await r.json();
      setHasRecording(Boolean(st.has_recording));
      if (st.running) {
        setProgress(`真机采集中 ${st.scene_index}/${st.total_scenes} · ${st.scene_label || ""}`);
      } else {
        setProgress("");
      }
    } catch {
      // ignore transient poll errors
    }
  };

  useEffect(() => {
    if (!connected) return;
    void refreshStatus();
  }, [connected]);

  const control = async (action: Action) => {
    if (!connected) return;
    // Process deliberate keypresses in order, even if the socket is one frame behind.
    if (lock.current && action !== "previous" && action !== "next") return;
    if (queue.current.length >= 3) return;
    queue.current.push(action);
    if (lock.current) return;
    lock.current = true;
    setBusy(true);
    setError("");
    const isLongCapture = action === "record-vm-suite" || action === "start";
    const pollTimer = isLongCapture ? window.setInterval(() => { void refreshStatus(); }, 500) : 0;
    try {
      while (queue.current.length) {
        const command = queue.current.shift()!;
        const cancel = new AbortController();
        const timeoutMs = ["record-vm-suite", "start"].includes(command) ? 120000 : command === "record-vm" ? 25000 : 10000;
        const timer = window.setTimeout(() => cancel.abort(), timeoutMs);
        try {
          const response = await fetch("/api/stage/" + command + "?rev=" + revision.current, {
            method: "POST", signal: cancel.signal,
          });
          const data = await response.json();
          if (!response.ok) {
            if (response.status === 409) {
              const state = await fetch("/api/state", {signal: cancel.signal, cache: "no-store"});
              revision.current = (await state.json()).stage?.rev ?? -1;
            }
            // Keep the short notice even if the running backend is still the previous build.
            setError(data.message?.split("；不会用实时基线代替")[0] || "步骤未更新，请重试");
            break;
          }
          revision.current = data.revision;
        } finally {
          clearTimeout(timer);
        }
      }
    } catch {
      setError("未收到演示服务确认，请刷新公屏");
    } finally {
      if (pollTimer) clearInterval(pollTimer);
      queue.current.length = 0;
      lock.current = false;
      setBusy(false);
      setProgress("");
      void refreshStatus();
    }
  };
  useEffect(() => {
    if (!frame) return;
    const key = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey || !["ArrowLeft","PageUp","ArrowRight","PageDown"," "].includes(e.key)) return;
      e.preventDefault();
      e.stopImmediatePropagation();
      if (e.repeat) return;
      if (e.key === "ArrowLeft" || e.key === "PageUp") {
        if (frame.index > 0 || lock.current) void control("previous");
      } else if (frame.index < (frame.step_count ?? (frame.source === "vm" ? 5 : 25))) void control("next");
    };
    window.addEventListener("keydown", key, true);
    return () => window.removeEventListener("keydown", key, true);
  });
  return { control, busy, error: connected ? error : "连接中断，正在重连", progress, hasRecording };
}

// Interpolate only between confirmed measurements. Never run a client-side stopwatch.
function StageClock({ total, delta, index }: { total: number; delta: number | null; index: number }) {
  const previous = useRef(index);
  const measured = total ?? delta ?? 0;
  const [value, setValue] = useState(measured);
  useEffect(() => {
    const forward = previous.current + 1 === index;
    previous.current = index;
    if (!forward || !delta || window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
      setValue(measured);
      return;
    }
    const start = performance.now();
    let id = 0;
    const draw = (now: number) => {
      const progress = Math.min(1, Math.max(0, (now - start) / 520));
      setValue(measured - delta * (1 - progress) ** 2);
      if (progress < 1) id = requestAnimationFrame(draw);
    };
    draw(start);
    return () => cancelAnimationFrame(id);
  }, [measured, delta, index]);
  return <strong className="gs-clock-number" title="本场快照的累计耗时，不含讲解停顿">
    {value.toFixed(4)}<small> ms</small>
  </strong>;
}

// Only measured/modelled quantities with a unit become readouts; scene names
// like 9G, equipment IDs, IP addresses and rule priorities stay as prose.
const INLINE_QUANTITY = /(?<![\w.])([+−-]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?)([ \t\u00a0]*)(%|°C|(?:Gbps|Mbps|kbps|bps|kpps|pps|ms|µs|kW|W|s)(?![A-Za-z])|包|条|台)|(?<![\w.])\d+(?:\.\d+)?G(?![\w])/gu;

function StepEvidence({ text }: { text: string }) {
  const chunks = [];
  let cursor = 0;
  let count = 0;
  for (const match of text.matchAll(INLINE_QUANTITY)) {
    const [reading, value, gap, unit] = match;
    const start = match.index!;
    chunks.push(text.slice(cursor, start));
    if (value === undefined) {
      chunks.push(<strong className="gs-load-accent" key={start}>{reading}</strong>);
      cursor = start + reading.length;
      continue;
    }
    chunks.push(
      <span className="gs-inline-reading" key={start}>
        <StageNumber text={value} delay={Math.min(count++, 3) * 45}/>{gap}<small>{unit}</small>
      </span>
    );
    cursor = start + reading.length;
  }
  chunks.push(text.slice(cursor));
  return <>{chunks}</>;
}

export function GuidedStage({ snapshot, frame, actions }: {
  snapshot: SystemSnapshot; frame: StageFrame; actions: ReturnType<typeof useStageControl>;
}) {
  const {control, busy, error, progress} = actions;
  const {index, title, detail, ms, focus, total_ms} = frame;
  const scene = Math.max(0, Math.floor((index-1)/5));
  const phase = (index-1)%5;
  const [manual, setManual] = useState<ViewMode | null>(null);
  const [recenter, setRecenter] = useState(0);
  const [isFullscreen, setIsFullscreen] = useState(() => Boolean(document.fullscreenElement));
  const viewMode = manual ?? autoView(scene, phase);
  const toggleFullscreen = () => {
    if (document.fullscreenElement) {
      void document.exitFullscreen().catch(() => {});
    } else {
      void document.documentElement.requestFullscreen?.().catch(() => {});
    }
  };
  useEffect(() => {
    const onFs = () => setIsFullscreen(Boolean(document.fullscreenElement));
    document.addEventListener("fullscreenchange", onFs);
    return () => document.removeEventListener("fullscreenchange", onFs);
  }, []);
  useEffect(() => {
    const onViewKey = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey || e.shiftKey ||
          (e.target instanceof HTMLElement && e.target.closest("input, textarea, select, [contenteditable=true]"))) return;
      const key = e.key.toLowerCase();
      if (!["0", "1", "2", "3", "c", "f"].includes(key)) return;
      // Consume these locally before the live console's global view shortcuts.
      e.preventDefault();
      e.stopImmediatePropagation();
      if (e.repeat) return;
      if (key === "f") toggleFullscreen();
      else if (key === "c") setRecenter(n => n + 1);
      else setManual(key === "0" ? null : views[Number(key) - 1][0]);
    };
    window.addEventListener("keydown", onViewKey, true);
    return () => window.removeEventListener("keydown", onViewKey, true);
  }, []);
  const vm = frame.source === "vm";
  const vmLive = frame.source === "vm-live";
  const recorded = frame.source === "vm-recorded";
  const recordedTiming = recorded && frame.timing_basis != null;
  const phaseTimingLabel = frame.timing_basis ? {
    command: "指令往返耗时", local: "本机校验耗时", forecast: "前瞻求解耗时",
    observation: "复测等待耗时", ovs: "OVS 规则下发耗时",
  }[frame.timing_basis] : "本阶段耗时";
  const vmClock = vm || vmLive || recorded;
  const readoutKey = `${frame.source ?? "sim"}:${frame.rev}:${index}`;
  const labels = vmLive ? (frame.recorded_labels ?? Array.from({length: frame.step_count ?? 0}, (_, i) => `样本 ${i + 1}`))
    : vm ? ["准备", "基线", "下发", "查回", "清理"] : phases;
  const finished = index === (frame.step_count ?? (vm ? 5 : 25));
  const forecast = !vm && (vmLive ? index > 0 : phase === 2 && scene < 3) ? snapshot.forecast : null;
  const showingOutcome = !vm && !vmLive && phase >= 3;
  const recordedResponses: ResponseKind[] = ["meter", "scrub", "hybrid", "isolate", "reroute"];
  const response = showingOutcome ? (recorded ? recordedResponses[scene] : responseKind(snapshot.policies)) : null;
  const stageLoss = recorded ? frame.recorded_network?.loss_pct : snapshot.current_metrics.packet_loss_pct;
  const windowRounds = recorded ? frame.recorded_network?.loss_window_rounds : undefined;
  const result = response && phase === 4
    ? stageLoss == null ? "业务丢包未测得"
      : `${response === "isolate" ? "h4 对照业务" : "h3 业务"}${recorded ? "" : "（模型）"} · ${windowRounds ? `近 ${windowRounds} 轮最高` : ""}丢包 ${stageLoss.toFixed(2)}%`
    : undefined;
  const inspectingSpine2 = !vm && !vmLive && scene === 4 && phase === 2;
  const focusedStageRack = inspectingSpine2 ? "Rack-B2" : focus ? "Rack-" + focus : null;
  const scrubLink = showingOutcome && snapshot.policies.divert_scrubber
    ? snapshot.links.find(link => link.state === "diverted" && link.kind === "scrubber")
    : undefined;
  const stagePair = scrubLink?.target_rack ??
    (showingOutcome && snapshot.policies.dynamic_reroute ? "Rack-B2" : null);
  const outcome = scrubLink ? {
    destination: scrubLink.target_rack, context: focus ? "Rack-" + focus : null,
    path: scrubLink, label: "清洗目的地",
  } : stagePair ? {
    destination: stagePair, context: focus ? "Rack-" + focus : null,
    label: "· 42U · Spine-2",
    contextLabel: "· Spine-1 故障",
  } : undefined;
  // The HUD and the verdict must use the same full-resolution forecast.
  const metric = (vmLive || recorded ? null : forecast)?.pingpong_risk ? forecast?.scrub?.pred_b3_steady_c : forecast?.meter?.pred_a2_peak_c;
  const evidence = forecast && metric != null
    ? (forecast.pingpong_risk ? "B3 预测稳态 " : "A2 预测峰值 ") + metric.toFixed(2) + " °C　安全红线 " +
      (forecast.threshold_c ?? snapshot.policies.thermal_threshold_c).toFixed(1) + " °C"
    : detail;
  const lateralMode = {
    active: snapshot.active_scenario === "east_west_scan" || (index > 0 && scene === 3),
    isolated: Boolean(snapshot.policies.micro_segmentation) || (index > 0 && scene === 3 && phase >= 3),
    phase: index > 0 && scene === 3 ? phase : 3,
  };
  const accent = phase === 0 || frame.passed === false ? "#fda4af" : frame.passed ? "#6ee7b7" : "#7dd3fc";
  return <main className="gs" data-step={index}>
    <header>
      <div className="gs-scene">{vmLive ? "Mininet · 本轮记录" : vm ? "虚拟机 · 防御验证" : <><span>{scene + 1} / 5</span>{scenes[scene]}</>}</div>
      <ol>{labels.map((name,i) => <li key={name} aria-current={phase === i ? "step" : undefined} className={i < phase ? "done" : ""}>
        {i < phase ? <Check size={19}/> : <b>{i+1}</b>}{name}
      </li>)}</ol>
      <div className="gs-tools">
        {!index && !vmLive && <button disabled={busy} onClick={() => control("record-vm-suite")}>{busy ? (progress || "正在真机采集…") : recorded ? "重新真机采集 5 场" : "真机采集 5 场"}</button>}
        <button title="从第一场重新开始" disabled={busy} onClick={() => { setManual(null); setRecenter(n => n + 1); void control("restart"); }}><RotateCcw size={17}/>重来</button>
        <button title="退出逐步演示" disabled={busy} onClick={() => control("exit")}><X size={18}/>退出</button>
      </div>
    </header>
    <section className="gs-room">
      <DataCenterScene racks={snapshot.racks} links={snapshot.links}
        viewMode={viewMode}
        recenter={recenter}
        stageLocked={true}
        stagePhase={focusedStageRack ? phase : -1}
        stagePair={stagePair}
        stageOutcome={outcome}
        lateralMode={lateralMode}
        focusedRack={focusedStageRack} onSelectRack={() => {}} onResetCamera={() => {}}/>
      <div className="gs-views" role="group" aria-label="演示视图">
        <button aria-pressed={!manual} aria-keyshortcuts="0" onClick={() => setManual(null)}
          title="按演示步骤自动切换"><kbd>0</kbd>自动</button>
        {views.map(([mode, label], i) => (
          <button key={mode} aria-pressed={viewMode === mode} aria-keyshortcuts={String(i + 1)}
            onClick={() => setManual(mode)} title={"固定为" + label + "视图，按 0 恢复自动"}>
            <kbd>{i+1}</kbd>{label}
          </button>
        ))}
        <button aria-keyshortcuts="C" title="重新对准故障位置" onClick={() => setRecenter(n => n + 1)}>
          <kbd>C</kbd>归位
        </button>
        <button aria-keyshortcuts="F" title="全屏 / 退出全屏 (快捷键 F)" onClick={toggleFullscreen}>
          <kbd>F</kbd>{isFullscreen ? "退出全屏" : "全屏"}
        </button>
      </div>
      {scrubLink && (
        <aside className="gs-route-key" aria-label="当前清洗路径">
          <span>清洗路径</span>
          <strong>{scrubLink.source_rack.replace("Rack-", "")} 核心 <ChevronRight size={20}/> {scrubLink.target_rack.replace("Rack-", "")} 清洗柜</strong>
        </aside>
      )}
      {forecast && (
        <aside className="gs-forecast" aria-label="物理模型前瞻">
          <span className="gs-model-tag">物理模型 · 30 s 预测</span>
          <LookaheadPanel variant="hud" forecast={forecast} revealForecast
            calibration={snapshot.calibration} policies={snapshot.policies}/>
        </aside>
      )}
      {(response || recorded || vm || vmLive || index === 0 || phase === 0 || phase === 4) &&
        <StageMeasurements key={readoutKey} frame={frame} response={response} result={result}
          modelScrub={recorded ? undefined : snapshot.current_metrics.model_scrub_gbps}
          modelMeter={recorded ? undefined : snapshot.policies.meter_rate_gbps}
          modelUpstream={recorded ? undefined : snapshot.current_metrics.model_upstream_cap_gbps}/>}
      {error && <div role="alert">{error}</div>}
    </section>
    <footer>
      <div aria-live="polite" className="gs-copy">
        <h1 style={{color:accent}}>{title}</h1>
        <p key={readoutKey}><StepEvidence text={evidence}/></p>
      </div>
      <div className="gs-clocks" data-measured={vmClock && (!recorded || recordedTiming)}
        aria-label={recorded && !recordedTiming ? "快照计时不可用" : vmClock ? "阶段计时" : "本机仿真计时"}>
        <div className="gs-clock">
          <span><Timer size={19}/>{vmLive ? "探测跨度" : recorded ? "本场阶段累计" : "本场总耗时"}</span>
          {recorded && !recordedTiming ? <strong>—</strong> : vmClock
            ? <strong key={readoutKey} className="gs-clock-number"><StageNumber text={total_ms.toFixed(recorded ? 2 : 4)} from={Math.max(0,total_ms - (ms ?? 0))}/><small> ms</small></strong>
            : <StageClock key={scene} total={total_ms} delta={ms} index={index}/>}
        </div>
        <div className="gs-clock gs-phase">
          <span>{vmLive ? "复测间隔" : phaseTimingLabel}</span>
          <strong key={readoutKey} className={ms == null ? undefined : "gs-clock-number"}>{ms == null ? "—" : <><StageNumber text={ms.toFixed(recorded ? 2 : 4)} delay={55}/><small> ms</small></>}</strong>
        </div>
        {!recorded && <div className="gs-note">{vmLive ? "非处置耗时" : vm ? "隔离网桥" : "本机仿真"}</div>}
        {recorded && !recordedTiming && index > 0 && <div className="gs-note">旧快照未标明计时口径</div>}
      </div>
      <div className="gs-nav">
      <button className="gs-back" title="左方向键 / Page Up" aria-keyshortcuts="ArrowLeft PageUp" disabled={!index && !busy} onClick={() => control("previous")}>
        <ChevronLeft size={20}/> 上一步
      </button>
      <button className="gs-go" disabled={busy && finished} onClick={() => control(finished ? (vmLive ? "exit" : "handoff") : "next")}>
        {finished && <Tablet size={20}/>}
        {busy ? "请稍候" : finished ? (vmLive ? "返回实时公屏" : "交给评委") : index === 0 ? "开始回放" : !vmLive && phase === 4 ? "下一场" : "下一步"}
        {!finished && <ChevronRight/>}
      </button>
      </div>
    </footer>
  </main>;
}

export function StagePad({frame,connected}:{frame:StageFrame; connected:boolean}) {
  return <main className="flex min-h-screen flex-col items-center justify-center gap-5 bg-slate-950 px-4 pb-[calc(1.5rem+env(safe-area-inset-bottom,0px))] text-slate-100 supports-[height:100dvh]:min-h-[100dvh]">
    <Tablet size={44} className="text-sky-300"/>
    <p className="text-xl text-sky-300">{connected ? "公屏演示中 · 只读" : "正在重连"}</p>
    <h1 className="text-3xl font-bold">{frame.title}</h1>
    <p className="text-lg text-slate-300">讲解结束后，可在这里操作机房仿真。</p>
  </main>;
}
