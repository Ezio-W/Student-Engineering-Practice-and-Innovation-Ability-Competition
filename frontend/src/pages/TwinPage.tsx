import { useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  Cpu,
  Eye,
  Flame,
  Globe,
  Layers,
  Maximize2,
  Minimize2,
  QrCode,
  RefreshCw,
  ShieldAlert,
  Tablet,
} from "lucide-react";
import { GuidedStage, useStageControl } from "../components/GuidedStage";
import { DataCenterScene } from "../components/DataCenterScene";
import { LookaheadPanel } from "../components/LookaheadPanel";
import { QrConnectModal } from "../components/QrConnectModal";
import { RackInspector } from "../components/RackInspector";
import { TelemetrySidebar } from "../components/TelemetrySidebar";
import { ResponseTradeoff, responseKind } from "../components/ResponseTradeoff";
import { useDigitalTwin } from "../hooks/useDigitalTwin";
import { useI18n } from "../i18n/i18n";
import { METER_LOSS_LIMIT_PCT } from "../types/lossTargets";

export function TwinPage() {
  const { snapshot, connected, sendCommand, padJoinedSeq, connectedClients } = useDigitalTwin();
  const { lang, toggleLang, t } = useI18n();
  const [rightTab, setRightTab] = useState<"telemetry" | "inspector">(() => {
    try {
      return new URLSearchParams(window.location.search).get("tab") === "inspector"
        ? "inspector"
        : "telemetry";
    } catch {
      return "telemetry";
    }
  });
  const [qrOpen, setQrOpen] = useState(false);
  const [expertMode, setExpertMode] = useState(false);
  const [isFullscreen, setIsFullscreen] = useState(() => Boolean(document.fullscreenElement));
  const actions = useStageControl(snapshot?.stage, connected);
  const prevScenarioRef = useRef<string>("normal");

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

  const qrOpenJoinedRef = useRef<number>(0);
  const qrOpenClientsRef = useRef<number>(0);

  useEffect(() => {
    if (qrOpen) {
      qrOpenJoinedRef.current = padJoinedSeq;
      qrOpenClientsRef.current = connectedClients;
    }
  }, [qrOpen]);

  useEffect(() => {
    if (!qrOpen) return;
    if (padJoinedSeq > qrOpenJoinedRef.current || connectedClients > qrOpenClientsRef.current) {
      setQrOpen(false);
    }
  }, [qrOpen, padJoinedSeq, connectedClients]);

  // Auto-open 42U inspector only when user explicitly triggers an east-west scan or clicks a rack;
  // keep telemetry visible on baseline load.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      const tag = (e.target as HTMLElement | null)?.tagName;
      if (tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT") return;
      if (e.key === "f" || e.key === "F") {
        e.preventDefault();
        if (e.repeat) return;
        toggleFullscreen();
      }
      if (e.key === "1") void sendCommand("set_view_mode", "physical");
      if (e.key === "2") void sendCommand("set_view_mode", "xray");
      if (e.key === "3") void sendCommand("set_view_mode", "thermal");
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  useEffect(() => {
    if (!snapshot || snapshot.stage) return;
    if (snapshot.active_scenario === "east_west_scan" && prevScenarioRef.current !== "east_west_scan") {
      setRightTab("inspector");
    }
    prevScenarioRef.current = snapshot.active_scenario;
  }, [snapshot]);

  if (!snapshot) {
    return (
      <div className="flex h-screen w-screen items-center justify-center bg-[#0b1120] text-slate-300">
        <div className="flex items-center gap-3 rounded-lg border border-slate-700 bg-slate-900 px-5 py-3 text-sm">
          <RefreshCw className="h-4 w-4 animate-spin text-sky-400" />
          {t("connecting")}
        </div>
      </div>
    );
  }

  if (snapshot.stage) return <GuidedStage snapshot={snapshot} frame={snapshot.stage} actions={actions}/>;

  const inspectedRack =
    snapshot.racks.find((r) => r.id === snapshot.focused_rack) ||
    snapshot.racks.find((r) => r.id === "Rack-A2") ||
    snapshot.racks[0];

  const latestLog = snapshot.event_logs[0];
  const { active_scenario, policies, current_metrics } = snapshot;

  // Plain-language guided status + direct 1-click action
  const thresh = policies.thermal_threshold_c ?? 33.8;
  const b3Hot = snapshot.live_calc.b3_temp_out_c >= thresh;
  const a2Hot = snapshot.live_calc.a2_temp_out_c >= thresh;
  const anyRackHot = b3Hot || a2Hot;
  // Demo degradation ceiling, not the backend's loss-improvement target.
  const controlledLossLimit = 10;
  const hybridActive = active_scenario === "ddos" && Boolean(policies.hybrid_guard);
  const liveMininet = snapshot.engine_mode === "mininet";
  const businessPath = active_scenario === "east_west_scan" ? "h1→h4" : "h1→h3";
  const businessLoss = liveMininet ? current_metrics.business_udp_loss_pct ?? null : current_metrics.packet_loss_pct;
  const response = active_scenario === "normal" ? null : responseKind(policies);
  const localMeterActive = active_scenario === "ddos" && response === "meter";
  const lossColorLimit = localMeterActive ? METER_LOSS_LIMIT_PCT : 2;
  const responseResult = businessLoss == null
    ? (lang === "zh" ? "业务丢包未测得" : "Business loss unavailable")
    : `${businessPath} · ${lang === "zh" ? (liveMininet ? "实测丢包" : "模型丢包") : (liveMininet ? "Measured loss" : "Model loss")} ${businessLoss.toFixed(2)}%`;
  const lossAboveTarget = businessLoss !== null && businessLoss > controlledLossLimit;
  const controlledDegradation = hybridActive && !anyRackHot && businessLoss !== null && !lossAboveTarget;
  const maxRackTemp = Math.max(snapshot.live_calc.a2_temp_out_c, snapshot.live_calc.b3_temp_out_c);

  const formatPps = (pps: number) =>
    pps >= 10000
      ? `${(pps / 1000).toFixed(0)} kpps`
      : pps >= 1000
        ? `${(pps / 1000).toFixed(1)} kpps`
        : `${Math.round(pps)} pps`;

  const guideState = (() => {
    if (active_scenario === "ddos") {
      if (policies.divert_scrubber && b3Hot) {
        return { kind: "alert" as const, text: lang === "zh"
          ? `B3 清洗柜温度超限：${snapshot.live_calc.b3_temp_out_c.toFixed(2)}°C（红线 ${thresh.toFixed(1)}°C），当前仍在牵引。`
          : `B3 over limit: ${snapshot.live_calc.b3_temp_out_c.toFixed(2)}°C (limit ${thresh.toFixed(1)}°C); diversion is still active.` };
      }
      if (hybridActive) {
        const loss = businessLoss === null ? (lang === "zh" ? "未测得" : "unavailable") : `${businessLoss.toFixed(2)}%`;
        const temperatures = `A2 ${snapshot.live_calc.a2_temp_out_c.toFixed(2)}°C / B3 ${snapshot.live_calc.b3_temp_out_c.toFixed(2)}°C`;
        const text = lang === "zh"
          ? `协同削峰已启用 · ${anyRackHot ? "机柜温度仍超线" : lossAboveTarget ? "双柜温度在红线内，丢包超目标" : controlledDegradation ? "可控降级" : "等待业务探测"}（${temperatures} · ${businessPath} 业务丢包 ${loss}${lossAboveTarget ? `，目标 ≤${controlledLossLimit}%` : ""}）`
          : `Hybrid shaping active · ${anyRackHot ? "thermal limit exceeded" : lossAboveTarget ? "temperatures within limits, loss above target" : controlledDegradation ? "controlled degradation" : "awaiting business probe"} (${temperatures} · ${businessPath} business loss ${loss}${lossAboveTarget ? `, target ≤${controlledLossLimit}%` : ""})`;
        return { kind: anyRackHot ? "alert" as const : controlledDegradation ? "success" as const : "warning" as const, text };
      }
      if (policies.divert_scrubber && snapshot.comparison.mitigated) {
        return { kind: "success" as const, text: t("guideDdosMitigated") };
      }
      if (localMeterActive) {
        if (a2Hot) return { kind: "alert" as const, text: t("guideDdosThermalBreach") };
        if (liveMininet && current_metrics.h3_egress_cap_mbps == null) return { kind: "warning" as const, text: lang === "zh"
          ? "已选择本地限流 · VM 限速未确认" : "Local Meter selected · VM cap not confirmed" };
        if (businessLoss === null) return { kind: "warning" as const, text: lang === "zh"
          ? "本地限流已启用 · 业务丢包未测得" : "Local Meter active · Business loss unavailable" };
        const acceptable = businessLoss <= METER_LOSS_LIMIT_PCT;
        return { kind: acceptable ? "success" as const : "alert" as const, text: lang === "zh"
          ? `本地限流已启用 · 业务丢包${acceptable ? "在可接受范围" : "超出目标"}（${businessLoss.toFixed(2)}% / 上限 ${METER_LOSS_LIMIT_PCT}%）`
          : `Local Meter active · Business loss ${acceptable ? "within target" : "above target"} (${businessLoss.toFixed(2)}% / limit ${METER_LOSS_LIMIT_PCT}%)` };
      }
      return { kind: "alert" as const, text: t("guideDdosAttack") };
    }
    if (active_scenario === "east_west_scan") {
      if (policies.micro_segmentation) {
        return { kind: "success" as const, text: t("guideScanMitigated") };
      }
      return { kind: "alert" as const, text: t("guideScanAttack") };
    }
    if (active_scenario === "spine_failure") {
      if (policies.dynamic_reroute) {
        return { kind: "success" as const, text: t("guideSpineMitigated") };
      }
      return { kind: "alert" as const, text: t("guideSpineAttack") };
    }
    return { kind: "normal" as const, text: t("guideNormal") };
  })();

  return (
    <div className="twin-normal-mode flex h-screen w-screen select-none flex-col overflow-hidden bg-[#0b1120] text-slate-100">
      {/* Clean Top Header Bar */}
      <header className="flex shrink-0 items-center justify-start gap-4 border-b border-slate-800 bg-slate-950/90 px-4 py-2">
        <div className="flex items-center gap-2">
          <button
            disabled={actions.busy || !connected}
            title="优先秒开已保存的 5 场真机快照；若暂无快照，在 Mininet 模式下自动采集，仿真模式下运行 5 场仿真"
            className="whitespace-nowrap rounded border border-amber-400/70 bg-amber-950/60 px-2 py-1 text-sm font-semibold text-amber-200 disabled:opacity-50"
            onClick={() => {
              setRightTab("telemetry");
              void actions.control("start");
            }}
          >
            {actions.busy ? (actions.progress || "正在准备…") : "逐步演示"}
          </button>
          <button
            disabled={actions.busy || !connected}
            title="连接 Ubuntu Mininet 虚拟机，自动依次实测 5 场场景并保存快照"
            className="whitespace-nowrap rounded border border-emerald-400/60 bg-emerald-950/50 px-2 py-1 text-xs font-semibold text-emerald-200 hover:bg-emerald-900/60 disabled:opacity-50"
            onClick={() => {
              setRightTab("telemetry");
              void actions.control("record-vm-suite");
            }}
          >
            {actions.busy && actions.progress
              ? actions.progress
              : actions.hasRecording
                ? "重采真机 5 场"
                : "真机采集 5 场"}
          </button>
          {connected && actions.error && <span role="alert" className="text-xs text-rose-300">{actions.error}</span>}
          <Layers className="h-4 w-4 text-sky-400" />
          <h1 className="text-sm font-semibold tracking-tight text-slate-100">
            {t("appTitle")}
          </h1>
        </div>

        <div className="flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-900 p-1">
          <button
            onClick={() => sendCommand("set_view_mode", "physical")}
            className={`flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium transition ${
              snapshot.view_mode === "physical"
                ? "bg-sky-600 text-white shadow"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            <Eye className="h-3.5 w-3.5" /> {t("physicalView")}
          </button>
          <button
            onClick={() => sendCommand("set_view_mode", "xray")}
            className={`flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium transition ${
              snapshot.view_mode === "xray"
                ? "bg-sky-600 text-white shadow"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            <Cpu className="h-3.5 w-3.5" /> {t("xrayView")}
          </button>
          <button
            onClick={() => sendCommand("set_view_mode", "thermal")}
            className={`flex items-center gap-1 rounded-md px-2 py-1 text-xs font-medium transition ${
              snapshot.view_mode === "thermal"
                ? "bg-amber-600 text-white shadow"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            <Flame className="h-3.5 w-3.5" /> {t("thermalView")}
          </button>
        </div>

        <div className="ml-auto flex items-center gap-1.5">
          <button
            onClick={() =>
              sendCommand("set_engine", snapshot.engine_mode === "mininet" ? "sim" : "mininet")
            }
            title="点击一键热切换：Python 仿真引擎 ↔ Mininet 真机 OpenFlow 1.3"
            className={`flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-semibold transition ${
              snapshot.engine_mode === "mininet"
                ? "border-emerald-500/70 bg-emerald-950/60 text-emerald-300"
                : "border-slate-700 bg-slate-900 text-sky-300 hover:border-sky-500"
            }`}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                snapshot.engine_mode === "mininet" ? "bg-emerald-400" : "bg-sky-400"
              }`}
            />
            {snapshot.engine_mode === "mininet" ? t("mininetEngine") : t("simEngine")}
          </button>

          <button
            onClick={toggleLang}
            className="flex items-center gap-1 rounded-md border border-sky-500/50 bg-sky-950/40 px-2.5 py-1 text-xs font-semibold text-sky-200 hover:bg-sky-900/60"
          >
            <Globe className="h-3.5 w-3.5" />
            {lang === "zh" ? "中文 / EN" : "EN / 中文"}
          </button>

          <Link
            to="/pad"
            className="flex items-center gap-1.5 rounded-md border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs font-medium text-slate-200 hover:border-sky-500 hover:text-sky-300"
          >
            <Tablet className="h-3.5 w-3.5" /> {t("ipadViewBtn")}
          </Link>

          <button
            type="button"
            aria-pressed={expertMode}
            onClick={() => setExpertMode((value) => !value)}
            className="whitespace-nowrap rounded-md border border-slate-700 bg-slate-900 px-2.5 py-1 text-xs font-medium text-slate-200 hover:border-sky-500 aria-pressed:border-sky-400 aria-pressed:text-sky-200"
          >
            {lang === "zh" ? "专家控制" : "Expert controls"}
          </button>

          <button
            type="button"
            onClick={toggleFullscreen}
            title="全屏 / 退出全屏 (快捷键 F)"
            className="flex items-center gap-1 rounded-md border border-slate-700 bg-slate-900 px-2 py-1 text-xs font-medium text-slate-200 hover:border-sky-500 hover:text-sky-300"
          >
            {isFullscreen ? <Minimize2 className="h-3.5 w-3.5" /> : <Maximize2 className="h-3.5 w-3.5" />}
            {isFullscreen ? "退出" : "全屏"}
          </button>

          <div
            className={`flex items-center gap-1.5 rounded-md border px-2 py-1 font-mono text-[11px] ${
              connected
                ? "border-emerald-500/40 bg-emerald-950/40 text-emerald-300"
                : "border-red-500/40 bg-red-950/40 text-red-300"
            }`}
          >
            <Activity className="h-3 w-3" />
            {connected ? t("live") : t("reconnecting")}
          </div>
        </div>
      </header>

      {/* Scenario Bar (expert only) */}
      {expertMode && (
      <div className="flex shrink-0 items-center justify-between border-b border-slate-800/80 bg-slate-900/60 px-4 py-1 text-xs">
        <div className="flex items-center gap-2">
          <span className="font-medium text-slate-400">{t("scenarioLabel")}</span>
          {(
            [
              ["normal", t("scNormal")],
              ["ddos", t("scDdos")],
              ["east_west_scan", t("scScan")],
              ["spine_failure", t("scSpine")],
            ] as const
          ).map(([key, label]) => (
            <button
              key={key}
              onClick={() => sendCommand("inject_scenario", key)}
              className={`rounded px-2.5 py-1 text-[11px] font-medium transition ${
                snapshot.active_scenario === key
                  ? key === "normal"
                    ? "bg-emerald-600 text-white"
                    : "bg-red-600 text-white"
                  : "bg-slate-800 text-slate-300 hover:bg-slate-700"
              }`}
            >
              {label}
            </button>
          ))}
          <button
            onClick={() => {

              sendCommand("reset");
            }}
            className="ml-1 rounded border border-slate-700 px-2 py-1 text-[11px] text-slate-300 hover:border-slate-500"
          >
            {t("resetBtn")}
          </button>

        </div>

      </div>
      )}

      {/* Main Content */}
      <div className="main-content flex min-h-0 flex-1">
        {/* Left: Always-Visible KPI Strip + Guided Banner + 3D Scene */}
        <div className="left-col flex min-w-0 flex-1 flex-col">
          {/* Live metrics and response status */}
          <div className="hud-top shrink-0 border-b border-slate-800 bg-slate-950/70 px-4 py-2">
            <div className="grid grid-cols-5 gap-2">
              <div className="rounded-lg border border-slate-800 bg-slate-900/90 px-3 py-1.5">
                <div className="flex items-center justify-between text-[11px] text-slate-400">
                  <span>{t("kpiThroughput")}</span>
                  <span className="font-mono text-[10px] tabular-nums text-slate-500">
                    {formatPps(snapshot.live_calc.live_pps)}
                  </span>
                </div>
                <div className="font-mono text-lg font-bold tabular-nums text-sky-300">
                  {current_metrics.throughput_gbps.toFixed(2)} <span className="text-xs font-normal text-slate-400">Gbps</span>
                </div>
              </div>
              <div className="rounded-lg border border-slate-800 bg-slate-900/90 px-3 py-1.5">
                <div className="flex items-center justify-between text-[11px] text-slate-400">
                  <span>{t("kpiLatency")}</span>
                  <span className="font-mono text-[10px] text-slate-500">
                    {liveMininet
                      ? `${businessPath} ${lang === "zh" ? "实测" : "Live"}`
                      : (lang === "zh" ? "模型估算" : "Model")}
                  </span>
                </div>
                <div className="font-mono text-lg font-bold tabular-nums text-emerald-300">
                  {current_metrics.latency_ms.toFixed(2)} <span className="text-xs font-normal text-slate-400">ms</span>
                </div>
              </div>
              <div
                className={`rounded-lg border px-3 py-1.5 ${
                  controlledDegradation
                    ? "border-cyan-500/60 bg-cyan-950/35"
                    : businessLoss !== null && businessLoss > lossColorLimit
                      ? "border-red-500/70 bg-red-950/50"
                      : "border-slate-800 bg-slate-900/90"
                }`}
              >
                <div className="flex flex-wrap items-center justify-between gap-x-1 text-[11px] text-slate-400"
                  title={liveMininet ? (lang === "zh" ? "本轮未收到的正常 UDP 业务探测包 ÷ 实际发出的探测包，不含异常流量" : "Undelivered UDP business probe packets divided by packets sent in this round; excludes attack traffic") : undefined}>
                  <span>{lang === "zh" ? "业务丢包率" : "Business Packet Loss"}</span>
                  <span className="font-mono text-[10px] text-slate-500">
                    {liveMininet ? `${businessPath} UDP` : (lang === "zh" ? "模型估算" : "Model")}
                  </span>
                </div>
                <div
                  className={`font-mono text-lg font-bold tabular-nums ${
                    controlledDegradation
                      ? "text-cyan-300"
                      : businessLoss === null ? "text-slate-400"
                      : businessLoss > lossColorLimit
                        ? "text-red-400"
                        : "text-emerald-300"
                  }`}
                >
                  {businessLoss === null
                    ? <span className="text-xs">{lang === "zh" ? "未测得" : "Unavailable"}</span>
                    : `${businessLoss.toFixed(2)}%`}
                </div>
              </div>
              <div
                className={`rounded-lg border px-3 py-1.5 transition ${
                  anyRackHot
                    ? "animate-pulse border-red-500 bg-red-950/65 shadow-lg shadow-red-950/40"
                    : "border-slate-800 bg-slate-900/90"
                }`}
              >
                <div className="flex items-center justify-between text-[11px] text-slate-400">
                  <span>{t("kpiThermal")}</span>
                  <span
                    className={`font-mono text-[10px] font-semibold ${
                      anyRackHot ? "text-red-300" : "text-slate-500"
                    }`}
                  >
                    {anyRackHot
                      ? `${t("kpiThermalBreach")} +${(maxRackTemp - thresh).toFixed(1)}°C`
                      : t("kpiThermalSafe")}
                  </span>
                </div>
                <div className="font-mono text-base font-bold tabular-nums">
                  <span className={a2Hot ? "text-red-400" : "text-sky-300"}>
                    {snapshot.live_calc.a2_temp_out_c.toFixed(2)}
                  </span>
                  <span className="mx-1 text-xs font-normal text-slate-500">/</span>
                  <span className={b3Hot ? "text-red-400" : "text-emerald-300"}>
                    {snapshot.live_calc.b3_temp_out_c.toFixed(2)}
                  </span>
                  <span className="ml-0.5 text-xs font-normal text-slate-400">°C</span>
                </div>
              </div>
              <div className="rounded-lg border border-slate-800 bg-slate-900/90 px-3 py-1.5">
                <div className="flex items-center justify-between text-[11px] text-slate-400">
                  <span>{t("kpiPue")}</span>
                  <span className="flex items-center gap-1 font-mono text-[10px] tabular-nums text-emerald-400">
                    <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" />
                    #{snapshot.live_calc.tick}
                  </span>
                </div>
                <div className="font-mono text-lg font-bold tabular-nums text-slate-100">
                  {current_metrics.pue.toFixed(3)}
                </div>
              </div>
            </div>
            {response && (
              <div className="mt-2 rounded-lg border border-slate-800 bg-slate-900/90 px-3 py-1.5">
                <ResponseTradeoff kind={response} limits={liveMininet ? current_metrics : undefined}
                  businessLoad={liveMininet ? current_metrics.business_load : undefined}
                  modelScrub={liveMininet ? undefined : current_metrics.model_scrub_gbps}
                  modelMeter={liveMininet ? undefined : policies.meter_rate_gbps}
                  modelUpstream={liveMininet ? undefined : current_metrics.model_upstream_cap_gbps}
                  lang={lang} result={responseResult}/>
              </div>
            )}
            {!response && liveMininet && active_scenario === "normal" && current_metrics.business_load &&
              (current_metrics.business_load.profile === "capacity" || current_metrics.business_load.baseline_mbps != null) && (
                <div className="mt-2 rounded-lg border border-slate-800 bg-slate-900/90 px-3 py-1.5 text-xs text-sky-200">
                  {lang === "zh" ? "无故障业务基线 · h1→h3" : "No-fault business baseline · h1→h3"} ·{" "}
                  {current_metrics.business_load.profile === "capacity"
                    ? `${current_metrics.business_load.progress ?? 0}/${current_metrics.business_load.total_rounds}`
                    : `${current_metrics.business_load.baseline_mbps?.toFixed(2)} Mbps`}
                  {current_metrics.business_load.offered_mbps != null && current_metrics.business_load.received_mbps != null && (
                    <span className="ml-3 text-slate-300">
                      {lang === "zh" ? "业务发送 → 实收" : "Sent → received"}{" "}
                      <span className="font-mono">{current_metrics.business_load.offered_mbps.toFixed(2)} → {current_metrics.business_load.received_mbps.toFixed(2)} Mbps</span>
                    </span>
                  )}
                </div>
            )}
            {/* Single-Line Guided Status Bar */}
            <div
              title={policies.auto_decision_reason || guideState.text}
              className={`mt-1 flex items-center justify-between gap-2 rounded-lg border px-2 py-1 text-xs ${
                guideState.kind === "alert"
                  ? "border-red-500/60 bg-red-950/40 text-red-100"
                  : guideState.kind === "success"
                    ? "border-emerald-500/50 bg-emerald-950/35 text-emerald-100"
                    : guideState.kind === "warning"
                      ? "border-amber-500/60 bg-amber-950/40 text-amber-100"
                      : "border-slate-800 bg-slate-900/70 text-slate-300"
              }`}
            >
              <div className="flex min-w-0 items-center gap-2 font-medium">
                {guideState.kind === "alert" ? (
                  <AlertTriangle className="h-4 w-4 shrink-0 text-red-400" />
                ) : guideState.kind === "warning" ? (
                  <AlertTriangle className="h-4 w-4 shrink-0 text-amber-400" />
                ) : (
                  <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
                )}
                <span className="truncate">{guideState.text}</span>
              </div>

              <span className="shrink-0 rounded border border-slate-700 bg-slate-900 px-2 py-0.5 text-slate-200">
                {lang === "zh" ? "自动处置" : "Automatic response"}
              </span>
            </div>
          </div>

          {/* 3D Viewport */}
          <div className="viewport-area relative min-h-0 flex-1">
            <DataCenterScene
              racks={snapshot.racks}
              links={snapshot.links}
              viewMode={snapshot.view_mode}
              focusedRack={snapshot.focused_rack}
              lateralMode={{
                active: active_scenario === "east_west_scan",
                isolated: Boolean(policies.micro_segmentation),
                phase: 3,
              }}
              onSelectRack={(rackId) => {
                sendCommand("focus_rack", rackId);
                setRightTab("inspector");
              }}
              onResetCamera={() => sendCommand("focus_rack", null)}
            />
            <div className="lookahead-hud pointer-events-auto absolute left-3 top-3 z-20">
              <LookaheadPanel
                variant="hud"
                forecast={snapshot.forecast}
                calibration={snapshot.calibration}
                policies={snapshot.policies}
                meterReadback={liveMininet ? {egressMbps: current_metrics.h3_egress_cap_mbps} : undefined}
                showCurrentPolicy
              />
            </div>
          </div>
        </div>

        {/* Right Sidebar */}
        <aside className="side-panel flex w-[370px] shrink-0 flex-col border-l border-slate-800 bg-slate-950/90">
          <div className="flex shrink-0 items-center justify-between border-b border-slate-800 px-2 py-1">
            <div className="flex rounded border border-slate-700 bg-slate-900 p-0.5">
              <button
                onClick={() => setRightTab("telemetry")}
                className={`rounded px-2 py-0.5 text-[11px] ${
                  rightTab === "telemetry" ? "bg-slate-700 text-white" : "text-slate-400"
                }`}
              >
                {t("tabTelemetry")}
              </button>
              <button
                onClick={() => setRightTab("inspector")}
                className={`rounded px-2 py-0.5 text-[11px] ${
                  rightTab === "inspector" ? "bg-slate-700 text-white" : "text-slate-400"
                }`}
              >
                {t("tabInspector")}
              </button>
            </div>
            <button
              onClick={() => setQrOpen(true)}
              title={snapshot.lan_pad_url ? `${t("qrModalTitle")} (${snapshot.lan_pad_url})` : t("qrModalTitle")}
              className="flex items-center gap-1 rounded border border-sky-500/60 bg-sky-950/60 px-1.5 py-0.5 text-[11px] font-semibold text-sky-200 hover:bg-sky-900/70"
            >
              <QrCode className="h-3.5 w-3.5" />
              {t("qrBtn")}
            </button>
          </div>
          <div className="min-h-0 flex-1">
            {rightTab === "inspector" && inspectedRack ? (
              <RackInspector
                rack={inspectedRack}
                flowRules={snapshot.flow_rules}
                onClose={() => setRightTab("telemetry")}
              />
            ) : (
              <TelemetrySidebar
                lossWarningThreshold={lossColorLimit}
                history={snapshot.telemetry_history}
                current={snapshot.current_metrics}
                liveCalc={snapshot.live_calc}
                flowRules={snapshot.flow_rules}
              />
            )}
          </div>
        </aside>
      </div>

      {/* Bottom Event Log */}
      <footer className="footer-bar flex h-8 shrink-0 items-center justify-between border-t border-slate-800 bg-slate-950 px-4 font-mono text-[11px]">
        <div className="flex items-center gap-2 truncate">
          <ShieldAlert
            className={`h-3.5 w-3.5 shrink-0 ${
              latestLog?.level === "critical"
                ? "text-red-400"
                : latestLog?.level === "success"
                  ? "text-emerald-400"
                  : "text-sky-400"
            }`}
          />
          <span className="text-slate-500">[{latestLog?.timestamp || "--:--:--"}]</span>
          <span className="truncate text-slate-200">{latestLog?.message || "Ready"}</span>
        </div>
        <span className="shrink-0 text-slate-500">
          {snapshot.engine_mode === "mininet" ? t("mininetEngine") : t("simEngine")}
        </span>
      </footer>

      <QrConnectModal
        open={qrOpen}
        url={snapshot.lan_pad_url || `${window.location.origin}/pad`}
        onClose={() => setQrOpen(false)}
      />
    </div>
  );
}
