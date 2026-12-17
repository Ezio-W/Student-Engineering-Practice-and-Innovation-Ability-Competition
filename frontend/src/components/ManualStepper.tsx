import { Check, ChevronRight } from "lucide-react";
import { useI18n } from "../i18n/i18n";
import type { CommandAction, LiveComputationStats, PolicyState, ScenarioType, TelemetryPoint } from "../types/protocol";

interface Props {
  scenario: ScenarioType;
  policies: PolicyState;
  metrics: TelemetryPoint;
  liveCalc: LiveComputationStats;
  onCommand: (action: CommandAction, value?: unknown) => void;
  onOpenInspector: () => void;
}

export function ManualStepper({
  scenario,
  policies,
  metrics,
  liveCalc,
  onCommand,
  onOpenInspector,
}: Props) {
  const { lang, t } = useI18n();
  const stage = liveCalc.step_stage;

  const s1Text =
    scenario === "ddos"
      ? `DDoS ${policies.attack_rate_gbps.toFixed(1)} Gbps`
      : scenario === "east_west_scan"
        ? lang === "zh"
          ? "48 kpps 横向扫描"
          : "48 kpps Scan"
        : scenario === "spine_failure"
          ? lang === "zh"
            ? "Spine-1 断链"
            : "Spine-1 Down"
          : t("stepIdleHint");

  const s2Text =
    scenario === "normal"
      ? lang === "zh"
        ? "8 机柜正常 · 32.2°C"
        : "8 Racks · 32.2°C"
      : scenario === "spine_failure"
        ? `Rack-B1 (${liveCalc.a2_temp_out_c.toFixed(1)}°C)`
        : `Rack-A2 · 18U · ${liveCalc.a2_temp_out_c.toFixed(1)}°C`;

  const s3Text = (() => {
    if (scenario === "normal") return lang === "zh" ? "基础转发流表 (5条)" : "Base Fwd (5 rules)";
    if (scenario === "ddos") {
      if (policies.hybrid_guard) return lang === "zh" ? "prio=320 防热乒乓协同" : "prio=320 Hybrid Guard";
      if (policies.divert_scrubber) return "prio=300 -> Rack-B3";
      if (policies.meter_rate_gbps !== null) return `Meter ${policies.meter_rate_gbps.toFixed(2)}G`;
      return lang === "zh" ? "待下发限速/清洗" : "Pending Policy";
    }
    if (scenario === "east_west_scan") {
      return policies.micro_segmentation ? "prio=400 DROP s2-eth3" : lang === "zh" ? "待下发微隔离" : "Pending DROP";
    }
    return policies.dynamic_reroute ? "OFPGT_FF prio=15 -> Spine-2" : lang === "zh" ? "待切换备用路径" : "Pending Reroute";
  })();

  const fmtMttr = (s: number) => (s > 0 && s < 1.0 ? `${Math.round(s * 1000)}ms` : `${s.toFixed(1)}s`);

  const s4ThermalFail =
    scenario === "ddos" &&
    policies.divert_scrubber &&
    (liveCalc.b3_temp_out_c >= policies.thermal_threshold_c ||
      liveCalc.a2_temp_out_c >= policies.thermal_threshold_c);

  const s4Text =
    scenario === "normal"
      ? `0.00% · RTT ${metrics.latency_ms.toFixed(2)}ms`
      : s4ThermalFail
        ? lang === "zh"
          ? `B3 过温 ${liveCalc.b3_temp_out_c.toFixed(1)}°C (热乒乓!)`
          : `B3 Hot ${liveCalc.b3_temp_out_c.toFixed(1)}°C (Ping-Pong!)`
        : stage === 4
          ? `${liveCalc.peak_loss_pct.toFixed(1)}%→${metrics.packet_loss_pct.toFixed(1)}% (${fmtMttr(liveCalc.actual_mttr_s)})`
          : `${lang === "zh" ? "峰值" : "Peak"} ${liveCalc.peak_loss_pct.toFixed(1)}% · ${fmtMttr(liveCalc.actual_mttr_s)}`;

  const steps = [
    { num: 1, title: t("step1Title"), detail: s1Text, done: stage >= 1, active: stage === 1 },
    { num: 2, title: t("step2Title"), detail: s2Text, done: stage >= 2, active: stage === 2 },
    { num: 3, title: t("step3Title"), detail: s3Text, done: stage >= 3, active: stage === 3 },
    { num: 4, title: t("step4Title"), detail: s4Text, done: stage === 4 && !s4ThermalFail, active: stage === 4 },
  ];

  return (
    <div className="mt-2 grid grid-cols-4 gap-2">
      {steps.map((st, idx) => (
        <div
          key={st.num}
          className={`relative flex items-center justify-between rounded-md border px-2.5 py-1.5 text-[11px] transition ${
            st.num === 4 && s4ThermalFail
              ? "border-red-500/80 bg-red-950/55 text-red-100"
              : st.done
                ? st.num === 4 && stage === 4
                  ? "border-emerald-500/70 bg-emerald-950/40 text-emerald-100"
                  : "border-sky-500/60 bg-sky-950/35 text-slate-100"
                : "border-slate-800 bg-slate-900/60 text-slate-400"
          }`}
        >
          <div className="min-w-0 flex-1">
            <div className="flex items-center gap-1 font-semibold">
              {st.done && (st.num < 4 || stage === 4) ? (
                <Check className="h-3 w-3 shrink-0 text-emerald-400" />
              ) : null}
              <span className="truncate">{st.title}</span>
            </div>
            <div className="truncate font-mono text-[10px] tabular-nums opacity-90">{st.detail}</div>
          </div>

          {st.num === 2 && scenario !== "normal" && stage < 4 && (
            <button
              onClick={() => {
                onCommand("set_view_mode", scenario === "ddos" ? "thermal" : "xray");
                onOpenInspector();
              }}
              className="ml-1.5 shrink-0 rounded border border-sky-400/50 bg-sky-900/50 px-1.5 py-0.5 text-[9px] font-semibold text-sky-200 hover:bg-sky-800"
            >
              {t("stepLocateBtn")}
            </button>
          )}

          {idx < 3 && (
            <ChevronRight className="ml-1 h-3.5 w-3.5 shrink-0 text-slate-600" />
          )}
        </div>
      ))}
    </div>
  );
}
