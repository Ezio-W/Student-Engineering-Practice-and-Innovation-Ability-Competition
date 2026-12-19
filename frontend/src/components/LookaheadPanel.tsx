import { useEffect, useId, useState } from "react";
import { ChevronDown, ChevronUp, Cpu, RotateCcw, Sparkles } from "lucide-react";
import { useI18n } from "../i18n/i18n";
import type { PolicyState, TwinCalibration, TwinForecast } from "../types/protocol";

interface LookaheadPanelProps {
  forecast?: TwinForecast | null;
  calibration?: TwinCalibration | null;
  policies: PolicyState;
  variant: "hud" | "pad";
  revealForecast?: boolean;
  showCurrentPolicy?: boolean;
  meterReadback?: { egressMbps?: number | null };
}

function toPolylinePoints(
  tArr: number[],
  yArr: number[],
  xOf: (t: number) => number,
  yOf: (temp: number) => number,
): string {
  const n = Math.min(tArr.length, yArr.length);
  const pts: string[] = [];
  for (let i = 0; i < n; i += 1) {
    pts.push(`${xOf(tArr[i]).toFixed(1)},${yOf(yArr[i]).toFixed(1)}`);
  }
  return pts.join(" ");
}

export function LookaheadPanel({
  forecast,
  calibration,
  policies,
  variant,
  revealForecast = false,
  showCurrentPolicy = false,
  meterReadback,
}: LookaheadPanelProps) {
  const { lang, t } = useI18n();
  const [expanded, setExpanded] = useState(true);
  const [replay, setReplay] = useState(0);
  const revealId = useId();

  const isActive = Boolean((forecast?.active_attack ?? true) && forecast?.meter && forecast?.scrub);
  const b3DriftAbs = Math.abs(calibration?.b3_drift_pct ?? 0);
  const a2DriftAbs = Math.abs(calibration?.a2_drift_pct ?? 0);
  const hasDriftWarn = a2DriftAbs >= 4 || b3DriftAbs >= 4;

  // Auto-expand on active DDoS rollout or significant thermal conductance drift
  useEffect(() => {
    if (isActive || hasDriftWarn) {
      setExpanded(true);
    }
  }, [isActive, hasDriftWarn]);

  const thresh = forecast?.threshold_c ?? policies.thermal_threshold_c ?? 33.8;
  const horizonS = forecast?.horizon_s ?? 30.0;

  if (variant === "hud" && !expanded) {
    return (
      <button
        onClick={() => setExpanded(true)}
        className="flex items-center gap-2 rounded-full border border-violet-500/60 bg-slate-950/90 px-3 py-1.5 text-xs font-semibold text-violet-200 shadow-lg backdrop-blur-md transition hover:border-violet-400 hover:bg-slate-900"
      >
        <span
          className={`h-2 w-2 rounded-full ${
            isActive ? "animate-pulse bg-emerald-400" : "bg-sky-400"
          }`}
        />
        <span>{t("lookaheadExpand")}</span>
        {forecast && (
          <span className="font-mono text-[10px] text-slate-400">
            {forecast.compute_ms.toFixed(2)} ms
          </span>
        )}
        <ChevronDown className="h-3.5 w-3.5 text-violet-300" />
      </button>
    );
  }

  // Compute SVG coordinate mapping
  const width = 300;
  const height = variant === "hud" ? 96 : 84;
  const padL = 28;
  const padR = 10;
  const padT = 10;
  const padB = 14;
  const plotW = width - padL - padR;
  const plotH = height - padT - padB;

  const meter = forecast?.meter ?? null;
  const scrub = forecast?.scrub ?? null;
  const hybrid = forecast?.hybrid ?? null;

  const allTemps: number[] = [thresh, 30.5];
  const pushTrace = (arr?: number[]) => {
    if (arr) {
      for (const v of arr) allTemps.push(v);
    }
  };
  pushTrace(meter?.a2_trace_c);
  pushTrace(meter?.b3_trace_c);
  if (isActive) {
    pushTrace(scrub?.a2_trace_c);
    pushTrace(scrub?.b3_trace_c);
    pushTrace(hybrid?.a2_trace_c);
  }

  const yMin = Math.min(29.5, Math.floor((Math.min(...allTemps) - 0.4) * 2) / 2);
  const yMax = Math.max(35.2, Math.ceil((Math.max(...allTemps) + 0.4) * 2) / 2);
  const ySpan = Math.max(1.0, yMax - yMin);

  const xOf = (sec: number) => padL + (Math.min(Math.max(sec, 0), horizonS) / horizonS) * plotW;
  const yOf = (temp: number) => padT + ((yMax - temp) / ySpan) * plotH;
  const yRed = yOf(thresh);

  const defaultTs = [0, 5, 10, 15, 20, 25, 30];
  const tMeter = meter?.t_s?.length ? meter.t_s : defaultTs;
  const tScrub = scrub?.t_s?.length ? scrub.t_s : defaultTs;
  const tHybrid = hybrid?.t_s?.length ? hybrid.t_s : defaultTs;

  const pingpongRisk = Boolean(forecast?.pingpong_risk);
  const animate = revealForecast && isActive;

  return (
    <div
      className={
        variant === "hud"
          ? "w-[316px] rounded-xl border border-violet-500/45 bg-slate-950/88 p-2 text-slate-100 shadow-2xl backdrop-blur-md"
          : "mt-3 rounded-xl border border-violet-500/40 bg-slate-900/85 p-2.5 text-slate-100"
      }
    >
      {/* Header */}
      <div className="mb-1 flex items-center justify-between gap-2">
        <div className="flex items-center gap-1.5">
          <span
            className={`h-2 w-2 rounded-full ${
              isActive ? "animate-pulse bg-emerald-400" : "bg-sky-400"
            }`}
          />
          <Sparkles className="h-3.5 w-3.5 text-violet-300" />
          <span className="text-[11px] font-semibold tracking-tight text-violet-200">
            {t("lookaheadHudTitle")}
          </span>
        </div>
        <div className="flex items-center gap-1.5">
          <span
            className={`whitespace-nowrap rounded px-1.5 py-0.5 font-mono text-[9.5px] font-semibold ${
              isActive
                ? "border border-emerald-500/40 bg-emerald-950/70 text-emerald-300"
                : "border border-sky-500/40 bg-sky-950/60 text-sky-300"
            }`}
          >
            <span className="mr-1 inline-block h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" />
            {isActive
              ? `${forecast?.compute_ms.toFixed(2) ?? "0.00"} ms · ${t("lookaheadActive")}`
              : `${forecast?.compute_ms.toFixed(2) ?? "0.02"} ms · ${t("lookaheadStandby")}`}
          </span>
          {animate && (
            <button
              type="button"
              onClick={() => setReplay(n => n + 1)}
              title={lang === "zh" ? "重播本轮预测曲线" : "Replay forecast curves"}
              aria-label={lang === "zh" ? "重播本轮预测曲线" : "Replay forecast curves"}
              className="rounded border border-slate-700/80 bg-slate-900 p-1 text-violet-200 hover:border-violet-400"
            >
              <RotateCcw size={12}/>
            </button>
          )}
          {variant === "hud" && (
            <button
              onClick={() => setExpanded(false)}
              title={t("lookaheadCollapse")}
              className="rounded border border-slate-700/80 bg-slate-900 px-1 py-0.5 text-[10px] text-slate-400 hover:border-slate-500 hover:text-slate-200"
            >
              <ChevronUp className="h-3 w-3" />
            </button>
          )}
        </div>
      </div>

      {/* A/B Mode Switcher: Predictive Twin ON vs Passive Thermometer Baseline */}
      {/* 30s Trajectory SVG Chart */}
      <div key={replay} className="rounded-lg border border-slate-800/90 bg-slate-950/80 p-1">
        <svg viewBox={`0 0 ${width} ${height}`} className="w-full overflow-visible">
          {/* Danger zone above redline */}
          <rect
            x={padL}
            y={padT}
            width={plotW}
            height={Math.max(0, yRed - padT)}
            fill="rgba(239, 68, 68, 0.11)"
          />

          {/* Horizontal grid lines */}
          {[yMin, thresh, yMax].map((val, idx) => {
            const yy = yOf(val);
            const isRed = idx === 1;
            return (
              <g key={`${val}-${idx}`}>
                <line
                  x1={padL}
                  y1={yy}
                  x2={width - padR}
                  y2={yy}
                  stroke={isRed ? "#ef4444" : "#1e293b"}
                  strokeWidth={isRed ? 1.2 : 0.8}
                  strokeDasharray={isRed ? "4 3" : undefined}
                />
                <text
                  x={padL - 3}
                  y={yy + 3}
                  textAnchor="end"
                  fontSize={8}
                  fontFamily="ui-monospace, monospace"
                  fill={isRed ? "#fca5a5" : "#64748b"}
                >
                  {val.toFixed(1)}
                </text>
              </g>
            );
          })}

          {/* Redline label inside chart */}
          <text
            x={width - padR - 2}
            y={Math.max(padT + 8, yRed - 3)}
            textAnchor="end"
            fontSize={8}
            fontWeight="600"
            fill="#fca5a5"
          >
            {thresh.toFixed(1)}°C {t("lookaheadRedline")}
          </text>

          {/* Vertical time ticks: 0s, 10s, 20s, 30s */}
          {[0, 10, 20, 30].map((sec) => {
            const xx = xOf(sec);
            return (
              <g key={sec}>
                <line
                  x1={xx}
                  y1={padT}
                  x2={xx}
                  y2={padT + plotH}
                  stroke="#1e293b"
                  strokeWidth={0.7}
                />
                <text
                  x={xx}
                  y={height - 4}
                  textAnchor={sec === 0 ? "start" : sec === 30 ? "end" : "middle"}
                  fontSize={8}
                  fontFamily="ui-monospace, monospace"
                  fill="#64748b"
                >
                  +{sec}s
                </text>
              </g>
            );
          })}

          {/* Stale-backend notice when forecast is null */}
          {!forecast && (
            <text
              x={padL + plotW / 2}
              y={padT + plotH / 2 + 12}
              textAnchor="middle"
              fontSize={8.5}
              fill="#fbbf24"
            >
              {t("lookaheadStaleBackend")}
            </text>
          )}

          {/* Standby Curves */}
          {!isActive && meter?.a2_trace_c?.length ? (
            <>
              <polyline
                fill="none"
                stroke="#38bdf8"
                strokeWidth={1.8}
                points={toPolylinePoints(tMeter, meter.a2_trace_c, xOf, yOf)}
              />
              {meter.b3_trace_c?.length ? (
                <polyline
                  fill="none"
                  stroke="#14b8a6"
                  strokeWidth={1.5}
                  strokeDasharray="3 2"
                  points={toPolylinePoints(tMeter, meter.b3_trace_c, xOf, yOf)}
                />
              ) : null}
              <circle
                cx={xOf(tMeter[tMeter.length - 1])}
                cy={yOf(meter.a2_trace_c[meter.a2_trace_c.length - 1])}
                r={2.5}
                fill="#38bdf8"
              />
            </>
          ) : null}

          {/* Active 3-Strategy What-If Curves */}
          {isActive && meter && scrub ? (
            <g clipPath={animate ? `url(#${revealId})` : undefined}>
              {animate && <defs>
                <clipPath id={revealId}>
                  <rect className="forecast-reveal" x={padL - 3} y={0} width={plotW + 6} height={height}/>
                </clipPath>
              </defs>}
              {/* 1. Meter (A2) */}
              {meter.a2_trace_c?.length ? (
                <>
                  <polyline
                    fill="none"
                    stroke={meter.breaches_redline ? "#f87171" : "#34d399"}
                    strokeWidth={1.8}
                    strokeDasharray={meter.breaches_redline ? "4 2.5" : undefined}
                    points={toPolylinePoints(tMeter, meter.a2_trace_c, xOf, yOf)}
                  />
                  <circle
                    cx={xOf(tMeter[tMeter.length - 1])}
                    cy={yOf(meter.a2_trace_c[meter.a2_trace_c.length - 1])}
                    r={2.5}
                    fill={meter.breaches_redline ? "#f87171" : "#34d399"}
                  />
                </>
              ) : null}

              {/* 2. Scrub@B3 (show B3 curve when pingpongRisk, else A2 curve) */}
              {(() => {
                const scrubY = pingpongRisk ? scrub.b3_trace_c : scrub.a2_trace_c;
                if (!scrubY?.length) return null;
                const scrubStroke = pingpongRisk ? "#f59e0b" : "#a78bfa";
                return (
                  <>
                    <polyline
                      fill="none"
                      stroke={scrubStroke}
                      strokeWidth={pingpongRisk ? 1.8 : 2.1}
                      strokeDasharray={pingpongRisk ? "3 2" : undefined}
                      points={toPolylinePoints(tScrub, scrubY, xOf, yOf)}
                    />
                    <circle
                      cx={xOf(tScrub[tScrub.length - 1])}
                      cy={yOf(scrubY[scrubY.length - 1])}
                      r={2.6}
                      fill={scrubStroke}
                    />
                  </>
                );
              })()}

              {/* 3. Hybrid Guard prio=320 (A2) */}
              {hybrid?.a2_trace_c?.length ? (
                <>
                  <polyline
                    fill="none"
                    stroke="#22d3ee"
                    strokeWidth={forecast?.recommended === "hybrid" || pingpongRisk ? 2.2 : 1.3}
                    opacity={forecast?.recommended === "hybrid" || pingpongRisk ? 1 : 0.72}
                    points={toPolylinePoints(tHybrid, hybrid.a2_trace_c, xOf, yOf)}
                  />
                  <circle
                    cx={xOf(tHybrid[tHybrid.length - 1])}
                    cy={yOf(hybrid.a2_trace_c[hybrid.a2_trace_c.length - 1])}
                    r={2.5}
                    fill="#22d3ee"
                  />
                </>
              ) : null}
            </g>
          ) : null}
          {animate && <svg x={padL} y={padT} width={plotW} height={plotH} overflow="visible" aria-hidden="true">
            <line className="forecast-sweep" x1={0} y1={0} x2={0} y2={plotH}
              stroke="#c4b5fd" strokeWidth={1} strokeDasharray="2 2"/>
          </svg>}
        </svg>

        {/* Compact Legend */}
        <div className="mt-0.5 flex flex-wrap items-center justify-between gap-x-2 px-1 text-[9.5px] text-slate-300">
          {!isActive ? (
            <>
              <div className="flex items-center gap-2.5">
                <span className="flex items-center gap-1">
                  <span className="h-0.5 w-3 bg-sky-400" />
                  A2 {meter ? `${meter.pred_a2_steady_c.toFixed(1)}°C` : "--"}
                </span>
                <span className="flex items-center gap-1">
                  <span className="h-0.5 w-3 border-t border-dashed border-teal-400" />
                  B3 {meter ? `${meter.pred_b3_steady_c.toFixed(1)}°C` : "--"}
                </span>
              </div>
              <span className="text-[9px] text-slate-400">{t("lookaheadStandbyHint")}</span>
            </>
          ) : (
            <div className="flex w-full items-center justify-between gap-2">
              <span className="flex items-center gap-1">
                <span
                  className={`h-0.5 w-3 ${
                    meter?.breaches_redline
                      ? "border-t-2 border-dashed border-red-400"
                      : "bg-emerald-400"
                  }`}
                />
                {t("lookaheadMeterShort")}
              </span>
              <span className="flex items-center gap-1">
                <span
                  className={`h-0.5 w-3 ${
                    pingpongRisk
                      ? "border-t-2 border-dashed border-amber-400"
                      : "bg-violet-400"
                  }`}
                />
                {t("lookaheadScrubShort")}
                {pingpongRisk ? " (B3)" : ""}
              </span>
              <span className="flex items-center gap-1">
                <span className="h-0.5 w-3 bg-cyan-400" />
                {t("lookaheadHybridShort")}
              </span>
            </div>
          )}
        </div>
      </div>

      {/* 3-Strategy Verdict Strip (Active DDoS) */}
      {isActive && meter && scrub && (
        <div key={`verdict-${replay}`} className={`mt-1.5 grid grid-cols-3 gap-1 font-mono text-[9.5px]${animate ? " forecast-verdict" : ""}`}>
          {/* Meter */}
          <div
            className={`rounded border px-1.5 py-1 ${
              forecast?.recommended === "meter"
                ? "border-emerald-400/70 bg-emerald-950/50 text-emerald-100"
                : "border-slate-800 bg-slate-900/75 text-slate-300"
            }`}
          >
            <div className="flex items-center justify-between font-sans text-[9px] text-slate-400">
              <span>{t("lookaheadMeterShort")}</span>
              <span className={meter.breaches_redline ? "font-semibold text-red-400" : "text-emerald-400"}>
                {meter.breaches_redline ? t("whatIfBreach") : t("whatIfSafe")}
              </span>
            </div>
            <div className="mt-0.5 font-semibold tabular-nums">
              A2 {meter.pred_a2_peak_c.toFixed(2)}°C · {meter.pred_loss_pct.toFixed(1)}%
            </div>
          </div>

          {/* Scrub B3 */}
          <div
            className={`rounded border px-1.5 py-1 ${
              forecast?.recommended === "scrub"
                ? "border-violet-400/80 bg-violet-950/55 text-violet-100"
                : "border-slate-800 bg-slate-900/75 text-slate-300"
            }`}
          >
            <div className="flex items-center justify-between font-sans text-[9px] text-slate-400">
              <span>{t("lookaheadScrubShort")}</span>
              <span className={scrub.breaches_redline ? "font-semibold text-amber-400" : "text-emerald-400"}>
                {scrub.breaches_redline ? t("whatIfPingPong") : t("whatIfSafe")}
              </span>
            </div>
            <div className="mt-0.5 font-semibold tabular-nums">
              {pingpongRisk
                ? `B3 ${scrub.pred_b3_steady_c.toFixed(2)}°C`
                : `A2 ${scrub.pred_a2_peak_c.toFixed(2)}°C · ${scrub.pred_loss_pct.toFixed(1)}%`}
            </div>
          </div>

          {/* Hybrid Guard */}
          <div
            className={`rounded border px-1.5 py-1 ${
              forecast?.recommended === "hybrid"
                ? "border-cyan-400/80 bg-cyan-950/55 text-cyan-100"
                : "border-slate-800 bg-slate-900/75 text-slate-300"
            }`}
          >
            <div className="flex items-center justify-between font-sans text-[9px] text-slate-400">
              <span>{t("lookaheadHybridShort")}</span>
              <span
                className={
                  hybrid?.breaches_redline ? "font-semibold text-red-400" : "text-cyan-300"
                }
              >
                {hybrid ? (hybrid.breaches_redline ? t("whatIfBreach") : t("whatIfSafe")) : "--"}
              </span>
            </div>
            <div className="mt-0.5 font-semibold tabular-nums">
              {hybrid ? `A2 ${hybrid.pred_a2_peak_c.toFixed(2)}°C · ${hybrid.pred_loss_pct.toFixed(2)}%` : "--"}
            </div>
          </div>
        </div>
      )}

      {/* Recommendations are forecasts; current policy is shown separately. */}
      {isActive && showCurrentPolicy && (
        <p className="mt-1.5 px-1 text-[10px] text-slate-300">
          {lang === "zh" ? "当前策略：" : "Current policy: "}
          {policies.hybrid_guard ? (lang === "zh" ? "协同削峰" : "Hybrid")
            : policies.divert_scrubber ? (lang === "zh" ? "牵引 B3" : "B3 scrubbing")
            : policies.meter_rate_gbps != null
              ? meterReadback
                ? meterReadback.egressMbps != null
                  ? `Meter · s2 → h3 ${meterReadback.egressMbps.toFixed(2)} Mbps`
                  : (lang === "zh" ? "Meter · 出口限速未读回" : "Meter · Egress cap unavailable")
                : `Meter ${policies.meter_rate_gbps.toFixed(2)} Gbps ${lang === "zh" ? "（模型）" : "(model)"}`
            : (lang === "zh" ? "尚无限流或清洗" : "No Meter or scrubbing")}
        </p>
      )}
      {/* Compact 1-Line Impact Pill */}
      {isActive && meter && scrub ? (
        <div
          className={`mt-1.5 truncate rounded border px-2 py-0.5 text-[10px] ${
            forecast?.recommended === "hybrid"
              ? "border-cyan-500/50 bg-cyan-950/45 text-cyan-100"
              : forecast?.recommended === "scrub"
                ? "border-violet-500/50 bg-violet-950/45 text-violet-100"
                : "border-emerald-500/50 bg-emerald-950/45 text-emerald-100"
          }`}
        >
          {forecast?.recommended === "hybrid"
            ? lang === "zh"
              ? `预测 B3 ${scrub.pred_b3_steady_c.toFixed(1)}°C · 建议协同削峰`
              : `B3 forecast: ${scrub.pred_b3_steady_c.toFixed(1)}°C · Hybrid recommended`
            : forecast?.recommended === "scrub"
              ? lang === "zh"
                ? `预测仅限流会越线 · 建议牵引 B3`
                : `Meter forecast exceeds limit · B3 diversion recommended`
              : lang === "zh"
                ? `预测本地限流可守住红线 · 建议不启用清洗`
                : `Meter forecast within limit · Local Meter recommended`}
        </div>
      ) : null}

      {/* Online Self-Calibration Readout */}
      {calibration && (
        <div
          className={`mt-1.5 flex items-center justify-between rounded border px-2 py-1 font-mono text-[9.5px] ${
            hasDriftWarn
              ? "border-amber-500/60 bg-amber-950/40 text-amber-200"
              : "border-slate-800 bg-slate-900/70 text-slate-300"
          }`}
        >
          <span className="flex items-center gap-1 font-sans text-[9.5px] text-slate-400">
            <Cpu className="h-3 w-3 text-sky-400" />
            {t("lookaheadCalLabel")}
          </span>
          <span className="tabular-nums">
            A2 {calibration.a2_drift_pct >= 0 ? "+" : ""}
            {calibration.a2_drift_pct.toFixed(1)}% · B3 {calibration.b3_drift_pct >= 0 ? "+" : ""}
            {calibration.b3_drift_pct.toFixed(1)}% · RMSE {calibration.rmse_c.toFixed(2)}°C
          </span>
        </div>
      )}
    </div>
  );
}
