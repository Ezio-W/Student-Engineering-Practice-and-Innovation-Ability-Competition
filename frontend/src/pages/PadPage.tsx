import { useEffect } from "react";
import { Link } from "react-router-dom";
import { Activity, Globe, Monitor, RefreshCw, Shield, Sliders, Zap } from "lucide-react";
import { StagePad } from "../components/GuidedStage";
import { BusinessLoadPanel } from "../components/BusinessLoadPanel";
import { LookaheadPanel } from "../components/LookaheadPanel";
import { useDigitalTwin } from "../hooks/useDigitalTwin";
import { useI18n } from "../i18n/i18n";

export function PadPage() {
  const { snapshot, connected, sendCommand, notifyPadJoined } = useDigitalTwin();
  const { lang, toggleLang, t } = useI18n();

  useEffect(() => {
    if (connected) {
      notifyPadJoined();
    }
  }, [connected, notifyPadJoined]);

  if (!snapshot) {
    return (
      <div className="flex h-screen w-full items-center justify-center bg-[#0b1120] text-slate-300 supports-[height:100dvh]:h-[100dvh]">
        {t("connecting")}
      </div>
    );
  }

  if (snapshot.stage) return <StagePad frame={snapshot.stage} connected={connected}/>;

  const {
    active_scenario,
    policies,
    current_metrics,
    view_mode,
  } = snapshot;
  const b3Airflow = snapshot.b3_airflow_scale;
  const b3Derated = b3Airflow != null && b3Airflow < 1;

  return (
    <div className="flex h-screen w-full flex-col overflow-y-auto bg-[#0b1120] p-3 pb-[calc(1.5rem+env(safe-area-inset-bottom,0px))] text-slate-100 supports-[height:100dvh]:h-[100dvh]">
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

      <div className="grid flex-1 grid-cols-1 gap-3 lg:grid-cols-3">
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

            <fieldset className="mt-3 rounded-xl border border-slate-700/80 px-3 pb-2.5 pt-1">
              <legend className="px-1 text-xs font-medium text-slate-300">
                {lang === "zh" ? "环境条件" : "Environment conditions"}
              </legend>
              <label className="flex items-start gap-3 px-1 py-1.5 text-slate-200">
                <input
                  type="checkbox"
                  className="mt-1 h-4 w-4 shrink-0 accent-amber-400"
                  checked={b3Derated}
                  disabled={!connected || b3Airflow == null}
                  onChange={(event) => {
                    void sendCommand("set_rack_cooling", {
                      rack: "B3",
                      airflow_scale: event.currentTarget.checked ? 0.75 : 1,
                    });
                  }}
                />
                <span>
                  <span className="block text-sm font-semibold">
                    {lang === "zh" ? "B3 散热降额" : "B3 cooling derate"}
                  </span>
                  <span className="mt-1 block text-xs text-slate-400">
                    {b3Airflow == null
                      ? (lang === "zh" ? "后端未提供风量状态" : "Airflow status unavailable")
                      : (lang === "zh" ? `当前模型风量 ${Math.round(b3Airflow * 100)}% · 可与当前工况叠加`
                        : `Model airflow ${Math.round(b3Airflow * 100)}% · independent of the active scenario`)}
                  </span>
                </span>
              </label>
            </fieldset>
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
              disabled={current_metrics.business_load?.profile === "capacity"}
              onChange={(e) => sendCommand("set_attack_rate", Number(e.target.value))}
              className="h-2 w-full cursor-pointer accent-sky-500"
            />
          </div>
          {snapshot.engine_mode === "mininet" && <BusinessLoadPanel
            load={current_metrics.business_load} connected={connected} lang={lang}
            baselineMode={active_scenario === "normal"}
            meterMode={active_scenario === "ddos" && policies.meter_rate_gbps != null
              && !policies.divert_scrubber && !policies.hybrid_guard && current_metrics.h3_egress_cap_mbps != null}
            scanMode={active_scenario === "east_west_scan"}/>}
        </section>

        {/* Column 2: SDN Policy Control */}
        <section className="flex flex-col justify-between rounded-2xl border border-slate-800 bg-slate-950/80 p-3">
          <div>
            <div className="mb-2 flex items-center gap-2 text-sm font-semibold text-sky-300">
              <Sliders className="h-4 w-4" /> {lang === "zh" ? "自动处置状态" : "Automatic response"}
            </div>

            <dl className="mb-3 divide-y divide-slate-800 rounded-xl border border-slate-700 bg-slate-900 px-3 text-sm">
              {([
                [lang === "zh" ? "本地限流" : "Local Meter", policies.meter_rate_gbps == null
                  ? null : `${policies.meter_rate_gbps.toFixed(2)} Gbps`],
                [t("padScrubberLabel"), policies.divert_scrubber ? "B3" : null],
                [lang === "zh" ? "协同削峰" : "Hybrid guard", policies.hybrid_guard ? t("autoOnTag") : null],
                [t("padMicroLabel"), policies.micro_segmentation ? t("autoOnTag") : null],
                [t("padRerouteLabel"), policies.dynamic_reroute ? t("autoOnTag") : null],
              ] as const).map(([label, value]) => (
                <div key={label} className="flex justify-between gap-3 py-2">
                  <dt className="text-slate-300">{label}</dt>
                  <dd className={value ? "font-mono text-emerald-300" : "text-slate-400"}>
                    {value ?? (lang === "zh" ? "未启用" : "Inactive")}
                  </dd>
                </div>
              ))}
            </dl>
            {policies.auto_decision_reason && (
              <p className="mb-3 rounded-lg border border-slate-700 px-3 py-2 text-xs text-slate-200">
                {policies.auto_decision_reason}
              </p>
            )}
            <div className="space-y-1.5">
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

        {/* Column 3: Current results */}
        <section className="flex flex-col rounded-2xl border border-slate-800 bg-slate-950/80 p-3">
          <h2 className="mb-2 flex items-center gap-2 text-sm font-semibold text-emerald-300">
            <Shield className="h-4 w-4" /> {lang === "zh" ? "当前结果" : "Current results"}
          </h2>

          <dl className="grid grid-cols-2 gap-px overflow-hidden rounded-xl border border-slate-800 bg-slate-800">
            {([
              [t("padLoss"), current_metrics.packet_loss_pct, 2, "%"],
              [t("padLat"), current_metrics.latency_ms, 2, "ms"],
              [lang === "zh" ? "网络吞吐" : "Throughput", current_metrics.throughput_gbps, 2, "Gbps"],
              [lang === "zh" ? "活动流表" : "Active flows", current_metrics.active_rules, 0, lang === "zh" ? "条" : ""],
            ] as const).map(([label, value, digits, unit]) => (
              <div key={label} className="min-w-0 bg-[#111a2a] p-3">
                <dt className="text-xs text-slate-400">{label}</dt>
                <dd className="mt-1 font-mono text-xl font-semibold tabular-nums text-sky-200">
                  {connected ? value.toFixed(digits) : "—"}
                  {connected && unit && <small className="ml-1 text-xs text-slate-300">{unit}</small>}
                </dd>
              </div>
            ))}
          </dl>

          <div className="mt-3">
            <LookaheadPanel variant="pad" forecast={snapshot.forecast}
              calibration={snapshot.calibration} policies={policies}/>
          </div>

          {/* 8-Rack Mini Thermal & Status Matrix */}
          <div className="mt-3 rounded-xl border border-slate-800 bg-slate-900/80 p-3">
            <div className="mb-2 text-[11px] font-medium text-slate-300">{lang === "zh" ? "机柜温度 · 模型" : "Rack temperatures · model"}</div>
            <div className="grid grid-cols-4 gap-1.5">
              {snapshot.racks.map((r) => {
                const isHot = r.temp_out_c >= policies.thermal_threshold_c || r.status === "attack";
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

        </section>
      </div>
    </div>
  );
}
