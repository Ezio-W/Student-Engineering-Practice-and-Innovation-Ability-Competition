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
  QrCode,
  RefreshCw,
  ShieldAlert,
  Tablet,
} from "lucide-react";
import { DataCenterScene } from "../components/DataCenterScene";
import { ManualStepper } from "../components/ManualStepper";
import { QrConnectModal } from "../components/QrConnectModal";
import { RackInspector } from "../components/RackInspector";
import { TelemetrySidebar } from "../components/TelemetrySidebar";
import { useDigitalTwin } from "../hooks/useDigitalTwin";
import { useI18n } from "../i18n/i18n";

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
  const prevScenarioRef = useRef<string>("normal");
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
    if (!snapshot) return;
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

  const inspectedRack =
    snapshot.racks.find((r) => r.id === snapshot.focused_rack) ||
    snapshot.racks.find((r) => r.id === "Rack-A2") ||
    snapshot.racks[0];

  const latestLog = snapshot.event_logs[0];
  const { active_scenario, policies, current_metrics } = snapshot;

  // Plain-language guided status + direct 1-click action
  const guideState = (() => {
    if (active_scenario === "ddos") {
      if (policies.divert_scrubber && snapshot.comparison.mitigated) {
        return { kind: "success" as const, text: t("guideDdosMitigated") };
      }
      if (snapshot.comparison.mitigated) {
        return { kind: "success" as const, text: t("guideDdosMeterMitigated") };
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
    <div className="flex h-screen w-screen select-none flex-col overflow-hidden bg-[#0b1120] text-slate-100">
      {/* Clean Top Header Bar */}
      <header className="flex shrink-0 items-center justify-between border-b border-slate-800 bg-slate-950/90 px-4 py-2">
        <div className="flex items-center gap-3">
          <div className="flex h-8 w-8 items-center justify-center rounded-md border border-sky-500/40 bg-sky-500/10 text-sky-400">
            <Layers className="h-4 w-4" />
          </div>
          <div>
            <h1 className="text-sm font-semibold tracking-tight text-slate-100">
              {t("appTitle")}
            </h1>
            <div className="text-[11px] text-slate-400">{t("appSub")}</div>
          </div>
        </div>

        <div className="flex items-center gap-1 rounded-lg border border-slate-800 bg-slate-900 p-1">
          <button
            onClick={() => sendCommand("set_view_mode", "physical")}
            className={`flex items-center gap-1.5 rounded-md px-3 py-1 text-xs font-medium transition ${
              snapshot.view_mode === "physical"
                ? "bg-sky-600 text-white shadow"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            <Eye className="h-3.5 w-3.5" /> {t("physicalView")}
          </button>
          <button
            onClick={() => sendCommand("set_view_mode", "xray")}
            className={`flex items-center gap-1.5 rounded-md px-3 py-1 text-xs font-medium transition ${
              snapshot.view_mode === "xray"
                ? "bg-sky-600 text-white shadow"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            <Cpu className="h-3.5 w-3.5" /> {t("xrayView")}
          </button>
          <button
            onClick={() => sendCommand("set_view_mode", "thermal")}
            className={`flex items-center gap-1.5 rounded-md px-3 py-1 text-xs font-medium transition ${
              snapshot.view_mode === "thermal"
                ? "bg-amber-600 text-white shadow"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            <Flame className="h-3.5 w-3.5" /> {t("thermalView")}
          </button>
        </div>

        <div className="flex items-center gap-2">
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

      {/* Scenario Bar */}
      <div className="flex shrink-0 items-center justify-between border-b border-slate-800/80 bg-slate-900/60 px-4 py-1.5 text-xs">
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
            onClick={() => sendCommand("reset")}
            className="ml-1 rounded border border-slate-700 px-2 py-1 text-[11px] text-slate-300 hover:border-slate-500"
          >
            {t("resetBtn")}
          </button>

          <button
            onClick={() => sendCommand("set_auto_pilot", !policies.auto_pilot)}
            className={`ml-2 flex items-center gap-1.5 rounded border px-2.5 py-1 text-[11px] font-semibold transition ${
              policies.auto_pilot
                ? "border-emerald-400 bg-emerald-950/70 text-emerald-200 shadow shadow-emerald-900/40"
                : "border-slate-700 bg-slate-800/80 text-slate-300 hover:border-sky-500"
            }`}
          >
            <span
              className={`h-2 w-2 rounded-full ${
                policies.auto_pilot ? "animate-pulse bg-emerald-400" : "bg-slate-500"
              }`}
            />
            {t("autoPilotBtn")} · {policies.auto_pilot ? t("autoOnTag") : t("autoOffTag")}
          </button>
        </div>

        <div className="flex items-center gap-3 text-[11px] text-slate-400">
          {snapshot.lan_pad_url && (
            <button
              onClick={() => setQrOpen(true)}
              title={t("qrModalTitle")}
              className="flex items-center gap-1.5 rounded border border-slate-700/80 bg-slate-900/80 px-2 py-0.5 text-slate-300 hover:border-sky-500/60 hover:text-sky-200"
            >
              <span>{t("ipadLanLabel")}</span>
              <code className="font-mono text-sky-300">{snapshot.lan_pad_url}</code>
            </button>
          )}
          <button
            onClick={() => setQrOpen(true)}
            className="flex items-center gap-1 rounded border border-sky-500/60 bg-sky-950/60 px-2 py-0.5 text-[11px] font-semibold text-sky-200 hover:bg-sky-900/70"
          >
            <QrCode className="h-3.5 w-3.5" />
            <span>{t("qrBtn")}</span>
          </button>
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
        </div>
      </div>

      {/* Main Content */}
      <div className="flex min-h-0 flex-1">
        {/* Left: Always-Visible KPI Strip + Guided Banner + 3D Scene */}
        <div className="flex min-w-0 flex-1 flex-col">
          {/* 4 Instant-Read KPI Cards + Manual Stepper + Plain-Language Action Banner */}
          <div className="shrink-0 border-b border-slate-800 bg-slate-950/70 px-4 py-2">
            <div className="grid grid-cols-4 gap-2.5">
              <div className="rounded-lg border border-slate-800 bg-slate-900/90 px-3 py-1.5">
                <div className="flex items-center justify-between text-[11px] text-slate-400">
                  <span>{t("kpiThroughput")}</span>
                  <span className="font-mono text-[10px] tabular-nums text-slate-500">
                    {(snapshot.live_calc.live_pps / 1000).toFixed(0)} kpps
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
                    {snapshot.engine_mode === "mininet"
                      ? t("kpiLatencyMininetTag")
                      : t("kpiLatencySimTag")}
                  </span>
                </div>
                <div className="font-mono text-lg font-bold tabular-nums text-emerald-300">
                  {current_metrics.latency_ms.toFixed(2)} <span className="text-xs font-normal text-slate-400">ms</span>
                </div>
              </div>
              <div
                className={`rounded-lg border px-3 py-1.5 ${
                  current_metrics.packet_loss_pct > 2
                    ? "border-red-500/70 bg-red-950/50"
                    : "border-slate-800 bg-slate-900/90"
                }`}
              >
                <div className="text-[11px] text-slate-400">{t("kpiLoss")}</div>
                <div
                  className={`font-mono text-lg font-bold tabular-nums ${
                    current_metrics.packet_loss_pct > 2 ? "text-red-400" : "text-emerald-300"
                  }`}
                >
                  {current_metrics.packet_loss_pct.toFixed(2)}%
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
                  {current_metrics.pue.toFixed(2)}
                </div>
              </div>
            </div>

            <ManualStepper
              scenario={active_scenario}
              policies={policies}
              metrics={current_metrics}
              liveCalc={snapshot.live_calc}
              onCommand={sendCommand}
              onOpenInspector={() => setRightTab("inspector")}
            />

            {/* Plain-Language Guided Banner */}
            <div
              className={`mt-2 flex flex-wrap items-center justify-between gap-2 rounded-lg border px-3 py-2 text-xs ${
                guideState.kind === "alert"
                  ? "border-red-500/60 bg-red-950/40 text-red-100"
                  : guideState.kind === "success"
                    ? "border-emerald-500/50 bg-emerald-950/35 text-emerald-100"
                    : "border-slate-800 bg-slate-900/70 text-slate-300"
              }`}
            >
              <div className="flex flex-col gap-1">
                <div className="flex items-center gap-2 font-medium">
                  {guideState.kind === "alert" ? (
                    <AlertTriangle className="h-4 w-4 shrink-0 text-red-400" />
                  ) : (
                    <CheckCircle2 className="h-4 w-4 shrink-0 text-emerald-400" />
                  )}
                  <span>{guideState.text}</span>
                </div>
                {policies.auto_pilot && policies.auto_decision_reason && (
                  <div className="pl-6 font-mono text-[11px] text-amber-300">
                    {policies.auto_decision_reason}
                  </div>
                )}
              </div>

              {/* Direct 1-click mitigation buttons (locked while Auto-Pilot is active) */}
              <div className="flex items-center gap-2">
                {policies.auto_pilot ? (
                  active_scenario !== "normal" ? (
                    <>
                      <span className="rounded border border-emerald-500/50 bg-emerald-950/60 px-2.5 py-1 text-[11px] font-semibold text-emerald-200">
                        {t("autoLockedBadge")}
                      </span>
                      <button
                        onClick={() => sendCommand("set_auto_pilot", false)}
                        className="rounded border border-slate-600 bg-slate-800 px-2 py-1 text-[11px] font-medium text-slate-200 hover:border-amber-400 hover:text-amber-200"
                      >
                        {t("switchManualBtn")}
                      </button>
                    </>
                  ) : null
                ) : (
                  <>
                    {active_scenario === "ddos" && !policies.divert_scrubber && (
                      <>
                        <button
                          onClick={() => sendCommand("set_meter_limit", 2.0)}
                          className="rounded border border-sky-400/60 bg-sky-900/60 px-2.5 py-1 text-[11px] font-semibold text-sky-100 hover:bg-sky-800"
                        >
                          {t("actMeterBtn")}
                        </button>
                        <button
                          onClick={() => sendCommand("toggle_scrubber", true)}
                          className="rounded bg-purple-600 px-2.5 py-1 text-[11px] font-semibold text-white shadow hover:bg-purple-500"
                        >
                          {t("actScrubBtn")}
                        </button>
                      </>
                    )}
                    {active_scenario === "east_west_scan" && !policies.micro_segmentation && (
                      <button
                        onClick={() => sendCommand("toggle_micro_segmentation", true)}
                        className="rounded bg-amber-600 px-2.5 py-1 text-[11px] font-semibold text-white shadow hover:bg-amber-500"
                      >
                        {t("actIsolateBtn")}
                      </button>
                    )}
                    {active_scenario === "spine_failure" && !policies.dynamic_reroute && (
                      <button
                        onClick={() => sendCommand("toggle_dynamic_reroute", true)}
                        className="rounded bg-emerald-600 px-2.5 py-1 text-[11px] font-semibold text-white shadow hover:bg-emerald-500"
                      >
                        {t("actRerouteBtn")}
                      </button>
                    )}
                  </>
                )}
              </div>
            </div>
          </div>

          {/* 3D Viewport */}
          <div className="relative min-h-0 flex-1">
            <DataCenterScene
              racks={snapshot.racks}
              links={snapshot.links}
              viewMode={snapshot.view_mode}
              focusedRack={snapshot.focused_rack}
              onSelectRack={(rackId) => {
                sendCommand("focus_rack", rackId);
                setRightTab("inspector");
              }}
              onResetCamera={() => sendCommand("focus_rack", null)}
            />
          </div>
        </div>

        {/* Right Sidebar */}
        <aside className="w-[370px] shrink-0 border-l border-slate-800 bg-slate-950/90">
          {rightTab === "inspector" && inspectedRack ? (
            <RackInspector
              rack={inspectedRack}
              flowRules={snapshot.flow_rules}
              onClose={() => setRightTab("telemetry")}
            />
          ) : (
            <TelemetrySidebar
              history={snapshot.telemetry_history}
              current={snapshot.current_metrics}
              liveCalc={snapshot.live_calc}
              flowRules={snapshot.flow_rules}
            />
          )}
        </aside>
      </div>

      {/* Bottom Event Log */}
      <footer className="flex h-8 shrink-0 items-center justify-between border-t border-slate-800 bg-slate-950 px-4 font-mono text-[11px]">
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
