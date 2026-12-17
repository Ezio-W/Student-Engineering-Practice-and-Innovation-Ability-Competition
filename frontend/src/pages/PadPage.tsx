import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { Activity, Globe, Monitor, RefreshCw, Shield, Sliders, Zap } from "lucide-react";
import { LookaheadPanel } from "../components/LookaheadPanel";
import { useDigitalTwin } from "../hooks/useDigitalTwin";
import { useI18n } from "../i18n/i18n";

function ToggleRow({
  label,
  sub,
  enabled,
  badge,
  disabled = false,
  onToggle,
}: {
  label: string;
  sub: string;
  enabled: boolean;
  badge: string;
  disabled?: boolean;
  onToggle: () => void;
}) {
  return (
    <button
      disabled={disabled}
      onClick={() => {
        if (!disabled) onToggle();
      }}
      className={`flex w-full items-center justify-between rounded-xl border px-3 py-2 text-left transition ${
        disabled
          ? "cursor-not-allowed opacity-55"
          : "active:scale-[0.99]"
      } ${
        enabled
          ? "border-sky-500/70 bg-sky-950/40"
          : "border-slate-700/80 bg-slate-900/90 hover:border-slate-600"
      }`}
    >
      <div className="flex items-center gap-3">
        <div
          className={`flex h-6 w-11 shrink-0 items-center rounded-full p-1 transition ${
            enabled ? "bg-sky-500" : "bg-slate-700"
          }`}
        >
          <div
            className={`h-4 w-4 rounded-full bg-white transition ${
              enabled ? "translate-x-5" : "translate-x-0"
            }`}
          />
        </div>
        <div>
          <div className="text-sm font-medium text-slate-100">{label}</div>
          <div className="text-[11px] text-slate-400">{sub}</div>
        </div>
      </div>
      <span
        className={`shrink-0 rounded border px-2 py-0.5 font-mono text-[10px] font-semibold uppercase ${
          enabled
            ? "border-emerald-500/60 bg-emerald-950/70 text-emerald-300"
            : "border-slate-700 bg-slate-800 text-slate-400"
        }`}
      >
        {enabled ? badge : "OFF"}
      </span>
    </button>
  );
}

export function PadPage() {
  const { snapshot, connected, sendCommand, notifyPadJoined } = useDigitalTwin();
  const { lang, toggleLang, t } = useI18n();
  const [meterDraft, setMeterDraft] = useState<number>(2.0);
  const [activePreset, setActivePreset] = useState<number | null>(null);

  const runDemoPreset = async (presetId: 1 | 2 | 3 | 4 | 5) => {
    const keepPredictive = snapshot?.policies.predictive_mode ?? true;
    setActivePreset(presetId);
    await sendCommand("reset");
    await sendCommand("set_auto_pilot", { enabled: true, predictive_mode: keepPredictive });
    if (presetId === 1) {
      sendCommand("set_view_mode", "thermal");
      sendCommand("focus_rack", "Rack-A2");
      await sendCommand("set_attack_rate", 3.0);
    } else if (presetId === 2) {
      sendCommand("set_view_mode", "thermal");
      sendCommand("focus_rack", "Rack-A2");
      await sendCommand("set_attack_rate", 9.0);
    } else if (presetId === 3) {
      sendCommand("set_view_mode", "xray");
      await sendCommand("inject_scenario", "east_west_scan");
    } else if (presetId === 4) {
      sendCommand("set_view_mode", "xray");
      await sendCommand("inject_scenario", "spine_failure");
    } else {
      sendCommand("set_view_mode", "thermal");
      sendCommand("focus_rack", "Rack-B3");
      await sendCommand("set_rack_cooling", { rack: "B3", airflow_scale: 0.75 });
      await new Promise((resolve) => setTimeout(resolve, 2600));
      await sendCommand("set_attack_rate", 9.0);
    }
  };

  useEffect(() => {
    if (connected) {
      notifyPadJoined();
    }
  }, [connected, notifyPadJoined]);

  if (!snapshot) {
    return (
      <div className="flex h-screen w-screen items-center justify-center bg-[#0b1120] text-slate-300">
        {t("connecting")}
      </div>
    );
  }

  const {
    active_scenario,
    policies,
    comparison,
    current_metrics,
    live_calc,
    view_mode,
    forecast,
    calibration,
  } = snapshot;

  return (
    <div className="flex h-screen w-screen flex-col overflow-y-auto bg-[#0b1120] p-3 text-slate-100">
      <header className="mb-2.5 flex shrink-0 flex-wrap items-center justify-between gap-2 rounded-xl border border-slate-800 bg-slate-950/90 px-4 py-2">
        <div className="flex items-center gap-3">
          <span className="font-mono text-sm font-bold tracking-wider text-slate-100">
            {t("padHeader")}
          </span>
          <span
            className={`flex items-center gap-1.5 rounded-full border px-2.5 py-0.5 font-mono text-[11px] ${
              connected
                ? "border-emerald-500/50 bg-emerald-950/50 text-emerald-300"
                : "border-red-500/50 bg-red-950/50 text-red-300"
            }`}
          >
            <Activity className="h-3 w-3" /> {connected ? t("padConnected") : t("padOffline")}
          </span>
        </div>

        <div className="flex items-center gap-2">
          <button
            onClick={toggleLang}
            className="flex items-center gap-1 rounded-lg border border-sky-500/50 bg-sky-950/40 px-3 py-1.5 text-xs font-semibold text-sky-200"
          >
            <Globe className="h-3.5 w-3.5" />
            {lang === "zh" ? "中文 / EN" : "EN / 中文"}
          </button>
          <button
            onClick={() => {
              setActivePreset(null);
              sendCommand("reset");
            }}
            className="flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-slate-200 active:scale-95"
          >
            <RefreshCw className="h-3.5 w-3.5" /> {t("resetBtn")}
          </button>
          <Link
            to="/twin"
            className="flex items-center gap-1.5 rounded-lg border border-slate-700 bg-slate-900 px-3 py-1.5 text-xs font-medium text-sky-300"
          >
            <Monitor className="h-3.5 w-3.5" /> {t("screenViewBtn")}
          </Link>
        </div>
      </header>

      <div className="mb-2 flex shrink-0 flex-wrap items-center gap-1.5 rounded-xl border border-slate-800 bg-slate-950/90 px-3 py-1.5 text-xs">
        <span className="font-semibold text-sky-300">{t("demoLabel")}</span>
        {(
          [
            [1, t("demoPreset1")],
            [2, t("demoPreset2")],
            [3, t("demoPreset3")],
            [4, t("demoPreset4")],
            [5, t("demoPreset5")],
          ] as const
        ).map(([id, label]) => (
          <button
            key={id}
            onClick={() => void runDemoPreset(id)}
            className={`rounded-lg border px-2.5 py-1 text-[11px] font-medium transition active:scale-95 ${
              activePreset === id && active_scenario !== "normal"
                ? "border-sky-400 bg-sky-900/60 text-sky-100"
                : "border-slate-700 bg-slate-900 text-slate-200 hover:border-sky-500/70"
            }`}
          >
            {label}
          </button>
        ))}
        <button
          onClick={() => {
            setActivePreset(null);
            void sendCommand("reset");
          }}
          className="rounded-lg border border-slate-700 bg-slate-900 px-2.5 py-1 text-[11px] font-medium text-slate-300 transition hover:border-emerald-500/70 hover:text-emerald-200 active:scale-95"
        >
          {t("demoPresetReset")}
        </button>
      </div>

      <div className="grid min-h-0 flex-1 grid-cols-1 gap-3 lg:grid-cols-3">
        {/* Column 1: Fault Injection */}
        <section className="flex flex-col justify-between rounded-2xl border border-slate-800 bg-slate-950/80 p-3">
          <div>
            <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-amber-300">
              <Zap className="h-4 w-4" /> {t("padCol1Title")}
            </div>

            <div className="space-y-2">
              {[
                { id: "ddos", title: t("padDdosTitle"), desc: t("padDdosDesc") },
                { id: "east_west_scan", title: t("padScanTitle"), desc: t("padScanDesc") },
                { id: "spine_failure", title: t("padSpineTitle"), desc: t("padSpineDesc") },
              ].map((item) => {
                const active = active_scenario === item.id;
                return (
                  <button
                    key={item.id}
                    onClick={() => sendCommand("inject_scenario", item.id)}
                    className={`w-full rounded-xl border px-3.5 py-2.5 text-left transition active:scale-[0.98] ${
                      active
                        ? "border-red-500 bg-red-950/50 text-red-100 shadow-lg shadow-red-950/30"
                        : "border-slate-700/80 bg-slate-900/90 text-slate-200 hover:border-slate-600"
                    }`}
                  >
                    <div className="flex items-center justify-between">
                      <span className="text-base font-semibold">{item.title}</span>
                      {active && (
                        <span className="rounded bg-red-600 px-2 py-0.5 text-[10px] font-bold uppercase text-white">
                          {t("padActiveTag")}
                        </span>
                      )}
                    </div>
                    <p className="mt-1 text-xs text-slate-400">{item.desc}</p>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="mt-4 rounded-xl border border-slate-800 bg-slate-900/80 p-3.5">
            <div className="mb-2 flex items-center justify-between text-xs">
              <span className="font-medium text-slate-300">{t("padAttackSlider")}</span>
              <span className="font-mono font-semibold text-sky-300">
                {policies.attack_rate_gbps.toFixed(1)} Gbps
              </span>
            </div>
            <input
              type="range"
              min={1}
              max={20}
              step={1}
              value={policies.attack_rate_gbps}
              onChange={(e) => sendCommand("set_attack_rate", Number(e.target.value))}
              className="h-2 w-full cursor-pointer accent-sky-500"
            />
          </div>
        </section>

        {/* Column 2: SDN Policy Control */}
        <section className="flex flex-col justify-between rounded-2xl border border-slate-800 bg-slate-950/80 p-3">
          <div>
            <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-sky-300">
              <Sliders className="h-4 w-4" /> {t("padCol2Title")}
            </div>

            <div className="mb-2">
              <ToggleRow
                label={t("autoPilotBtn")}
                sub={t("autoPilotSub")}
                enabled={policies.auto_pilot}
                badge={t("autoOnTag")}
                onToggle={() => sendCommand("set_auto_pilot", !policies.auto_pilot)}
              />
              {policies.auto_pilot && (
                <div className="mt-1.5 rounded-lg border border-emerald-500/45 bg-emerald-950/30 px-2.5 py-1 text-[10px] font-medium text-emerald-200">
                  {t("autoLockedBadge")}
                </div>
              )}
              {policies.auto_pilot && policies.auto_decision_reason && (
                <div className="mt-1.5 rounded-lg border border-amber-500/50 bg-amber-950/30 px-2.5 py-1.5 font-mono text-[10px] text-amber-200">
                  {policies.auto_decision_reason}
                </div>
              )}
            </div>

            <div
              className={`mb-2 rounded-xl border border-slate-800 bg-slate-900/80 p-2.5 ${
                policies.auto_pilot ? "opacity-55" : ""
              }`}
            >
              <div className="mb-2 flex items-center justify-between text-xs">
                <span className="font-medium text-slate-300">{t("padMeterSlider")}</span>
                <span className="font-mono font-semibold text-sky-300">
                  {(policies.meter_rate_gbps ?? meterDraft).toFixed(1)} Gbps
                </span>
              </div>
              <input
                type="range"
                min={0.5}
                max={10}
                step={0.5}
                disabled={policies.auto_pilot}
                value={policies.meter_rate_gbps ?? meterDraft}
                onChange={(e) => {
                  const v = Number(e.target.value);
                  setMeterDraft(v);
                  sendCommand("set_meter_limit", v);
                }}
                className={`h-2 w-full accent-sky-500 ${
                  policies.auto_pilot ? "cursor-not-allowed" : "cursor-pointer"
                }`}
              />
              <div className="mt-2 flex gap-2">
                <button
                  disabled={policies.auto_pilot}
                  onClick={() => sendCommand("set_meter_limit", meterDraft)}
                  className={`flex-1 rounded-lg py-1.5 text-xs font-medium text-white ${
                    policies.auto_pilot
                      ? "cursor-not-allowed bg-slate-700 text-slate-400"
                      : "bg-sky-600 hover:bg-sky-500"
                  }`}
                >
                  {t("padApplyMeter")}
                </button>
                <button
                  disabled={policies.auto_pilot}
                  onClick={() => sendCommand("set_meter_limit", null)}
                  className={`rounded-lg border border-slate-700 px-3 py-1.5 text-xs ${
                    policies.auto_pilot
                      ? "cursor-not-allowed text-slate-500"
                      : "text-slate-300 hover:border-slate-500"
                  }`}
                >
                  {t("padClearMeter")}
                </button>
              </div>
            </div>

            <div className="space-y-1.5">
              <ToggleRow
                label={t("padScrubberLabel")}
                sub={t("padScrubberSub")}
                enabled={policies.divert_scrubber}
                badge="ROUTED"
                disabled={policies.auto_pilot}
                onToggle={() => sendCommand("toggle_scrubber", !policies.divert_scrubber)}
              />
              <ToggleRow
                label={t("padMicroLabel")}
                sub={t("padMicroSub")}
                enabled={policies.micro_segmentation}
                badge="ENFORCED"
                disabled={policies.auto_pilot}
                onToggle={() =>
                  sendCommand("toggle_micro_segmentation", !policies.micro_segmentation)
                }
              />
              <ToggleRow
                label={t("padRerouteLabel")}
                sub={t("padRerouteSub")}
                enabled={policies.dynamic_reroute}
                badge="OPTIMIZED"
                disabled={policies.auto_pilot}
                onToggle={() => sendCommand("toggle_dynamic_reroute", !policies.dynamic_reroute)}
              />
              <div className="rounded-xl border border-slate-700/80 bg-slate-900/90 p-3">
                <div className="mb-2 text-xs font-medium text-slate-300">{t("padViewModeTitle")}</div>
                <div className="grid grid-cols-3 gap-1.5">
                  {(
                    [
                      ["physical", t("physicalView")],
                      ["xray", t("xrayView")],
                      ["thermal", t("thermalView")],
                    ] as const
                  ).map(([mode, label]) => (
                    <button
                      key={mode}
                      onClick={() => sendCommand("set_view_mode", mode)}
                      className={`rounded-lg py-2 text-xs font-semibold transition ${
                        view_mode === mode
                          ? mode === "thermal"
                            ? "bg-amber-600 text-white"
                            : "bg-sky-600 text-white"
                          : "bg-slate-800 text-slate-300 hover:bg-slate-700"
                      }`}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>
            </div>
          </div>

          <button
            onClick={() => sendCommand("focus_rack", "Rack-A2")}
            className="mt-3 w-full rounded-xl border border-slate-700 bg-slate-900 py-2.5 text-xs font-semibold text-sky-300 hover:border-sky-500 active:scale-[0.99]"
          >
            {t("padFocusBtn")}
          </button>
        </section>

        {/* Column 3: Effectiveness Comparison */}
        <section className="flex flex-col justify-between rounded-2xl border border-slate-800 bg-slate-950/80 p-3">
          <div>
            <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-emerald-300">
              <Shield className="h-4 w-4" /> {t("padCol3Title")}
            </div>

            <div className="rounded-xl border border-slate-800 bg-slate-900/80 p-3">
              <div className="text-xs font-medium text-slate-400">{t("padCompSubtitle")}</div>
              <div className="mt-1 text-sm font-semibold text-slate-100">
                {lang === "zh" ? comparison.scenario_label_zh : comparison.scenario_label_en}
              </div>

              <div className="mt-4 space-y-3 text-sm">
                <div className="flex items-center justify-between border-b border-slate-800 pb-2">
                  <span className="text-slate-400">{t("padMttr")}</span>
                  <span className="font-mono font-semibold">
                    <span className="text-red-400">
                      {comparison.traditional_mttr_s < 60
                        ? `${comparison.traditional_mttr_s} s`
                        : `${Math.round(comparison.traditional_mttr_s / 60)} min`}
                    </span>
                    <span className="mx-1.5 text-slate-500">→</span>
                    <span className="text-emerald-400">
                      {comparison.sdn_mttr_s > 0 && comparison.sdn_mttr_s < 1.0
                        ? `${Math.round(comparison.sdn_mttr_s * 1000)} ms`
                        : `${comparison.sdn_mttr_s.toFixed(1)} s`}
                    </span>
                  </span>
                </div>
                <div className="flex items-center justify-between border-b border-slate-800 pb-2">
                  <span className="text-slate-400">{t("padLoss")}</span>
                  <span className="font-mono font-semibold">
                    <span className="text-red-400">{comparison.traditional_loss_pct.toFixed(1)}%</span>
                    <span className="mx-1.5 text-slate-500">→</span>
                    <span className="text-emerald-400">{current_metrics.packet_loss_pct.toFixed(2)}%</span>
                  </span>
                </div>
                <div className="flex items-center justify-between border-b border-slate-800 pb-2">
                  <span className="text-slate-400">{t("padLat")}</span>
                  <span className="font-mono font-semibold">
                    <span className="text-red-400">{comparison.traditional_latency_ms.toFixed(0)} ms</span>
                    <span className="mx-1.5 text-slate-500">→</span>
                    <span className="text-emerald-400">{current_metrics.latency_ms.toFixed(1)} ms</span>
                  </span>
                </div>
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">{t("padSameRack")}</span>
                  <span className="font-mono font-semibold text-emerald-400">
                    {t("padHealthyNote")}
                  </span>
                </div>
              </div>

              <div className="mt-5 space-y-2.5 text-xs">
                <div>
                  <div className="mb-1 flex justify-between text-slate-400">
                    <span>{t("padTradBar")}</span>
                    <span className="text-red-400">{t("padTradRisk")}</span>
                  </div>
                  <div className="h-3 w-full overflow-hidden rounded-full bg-slate-800">
                    <div className="h-full w-[88%] rounded-full bg-gradient-to-r from-slate-500 to-red-500" />
                  </div>
                </div>
                <div>
                  <div className="mb-1 flex justify-between text-slate-300">
                    <span>{t("padSdnBar")}</span>
                    <span className="text-emerald-400">
                      {comparison.mitigated ? t("padMitigated") : t("padMonitoring")}
                    </span>
                  </div>
                  <div className="h-3 w-full overflow-hidden rounded-full bg-slate-800">
                    <div
                      className={`h-full rounded-full transition-all duration-300 ${
                        comparison.mitigated ? "w-[96%] bg-emerald-500" : "w-[45%] bg-amber-500"
                      }`}
                    />
                  </div>
                </div>
              </div>
            </div>
          </div>

          {/* 30s Twin Lookahead & Online Calibration */}
          <LookaheadPanel
            variant="pad"
            forecast={forecast}
            calibration={calibration}
            policies={policies}
            onTogglePredictive={(enabled) => void sendCommand("set_predictive_mode", enabled)}
          />

          {/* 8-Rack Mini Thermal & Status Matrix */}
          <div className="mt-3 rounded-xl border border-slate-800 bg-slate-900/80 p-3">
            <div className="mb-2 text-[11px] font-medium text-slate-300">{t("padRackMatrixTitle")}</div>
            <div className="grid grid-cols-4 gap-1.5">
              {snapshot.racks.map((r) => {
                const isHot = r.temp_out_c >= 33.8 || r.status === "attack";
                const isWarn = r.status === "warning" || r.status === "isolated";
                const isDown = r.status === "down";
                return (
                  <button
                    key={r.id}
                    onClick={() => sendCommand("focus_rack", r.id)}
                    className={`rounded-lg border px-2 py-1.5 text-left font-mono text-[10px] transition active:scale-95 ${
                      isHot
                        ? "border-red-500/70 bg-red-950/40 text-red-200"
                        : isWarn
                          ? "border-purple-500/60 bg-purple-950/35 text-purple-200"
                          : isDown
                            ? "border-slate-600 bg-slate-800/80 text-slate-400"
                            : "border-slate-700/80 bg-slate-950/70 text-slate-200 hover:border-sky-500"
                    }`}
                  >
                    <div className="flex items-center justify-between font-semibold">
                      <span>{r.shortId}</span>
                      <span
                        className={`h-1.5 w-1.5 rounded-full ${
                          isHot ? "bg-red-400" : isWarn ? "bg-purple-400" : isDown ? "bg-slate-500" : "bg-emerald-400"
                        }`}
                      />
                    </div>
                    <div className="mt-0.5 tabular-nums opacity-90">{r.temp_out_c.toFixed(1)}°C</div>
                  </button>
                );
              })}
            </div>
          </div>

          <div className="mt-3 rounded-xl border border-slate-800 bg-slate-900/60 p-3 font-mono text-[11px] tabular-nums text-slate-300">
            <span className="mr-1.5 inline-block h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" />
            Tick #{live_calc.tick} · {(live_calc.live_pps / 1000).toFixed(1)} kpps · {current_metrics.throughput_gbps.toFixed(2)} Gbps · A2 {live_calc.a2_temp_out_c.toFixed(1)}°C
          </div>
        </section>
      </div>
    </div>
  );
}
