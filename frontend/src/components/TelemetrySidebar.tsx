import { useEffect, useRef } from "react";
import * as echarts from "echarts";
import { useI18n } from "../i18n/i18n";
import type { FlowRule, LiveComputationStats, TelemetryPoint } from "../types/protocol";

interface MiniChartProps {
  title: string;
  valueText: string;
  subText: string;
  color: string;
  timestamps: string[];
  values: number[];
}

function MetricLineChart({ title, valueText, subText, color, timestamps, values }: MiniChartProps) {
  const containerRef = useRef<HTMLDivElement>(null);
  const chartRef = useRef<echarts.ECharts | null>(null);

  useEffect(() => {
    if (!containerRef.current) return;
    const chart = echarts.init(containerRef.current);
    chartRef.current = chart;
    const onResize = () => chart.resize();
    window.addEventListener("resize", onResize);
    return () => {
      window.removeEventListener("resize", onResize);
      chart.dispose();
    };
  }, []);

  useEffect(() => {
    if (!chartRef.current) return;
    chartRef.current.setOption({
      animation: false,
      grid: { top: 8, right: 8, bottom: 18, left: 36 },
      xAxis: {
        type: "category",
        data: timestamps,
        axisLine: { lineStyle: { color: "#334155" } },
        axisLabel: { color: "#64748b", fontSize: 9, interval: 7 },
      },
      yAxis: {
        type: "value",
        splitLine: { lineStyle: { color: "#1e293b" } },
        axisLabel: { color: "#64748b", fontSize: 9 },
      },
      series: [
        {
          type: "line",
          data: values,
          smooth: true,
          showSymbol: false,
          lineStyle: { color, width: 2 },
          areaStyle: {
            color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: `${color}44` },
              { offset: 1, color: `${color}04` },
            ]),
          },
        },
      ],
    });
  }, [timestamps, values, color]);

  return (
    <div className="rounded-lg border border-slate-700/80 bg-slate-900/80 p-3">
      <div className="flex items-baseline justify-between">
        <span className="text-xs font-medium text-slate-300">{title}</span>
        <span className="text-[11px] text-slate-500">{subText}</span>
      </div>
      <div className="mt-0.5 text-lg font-semibold tracking-tight text-slate-100">{valueText}</div>
      <div ref={containerRef} className="mt-1 h-24 w-full" />
    </div>
  );
}

export function TelemetrySidebar({
  history,
  current,
  liveCalc,
  flowRules,
}: {
  history: TelemetryPoint[];
  current: TelemetryPoint;
  liveCalc: LiveComputationStats;
  flowRules: FlowRule[];
}) {
  const { t } = useI18n();
  const timestamps = history.map((p) => p.timestamp);
  const jointCost =
    0.6 * (current.packet_loss_pct / 100.0) +
    0.4 * Math.max(0, liveCalc.a2_temp_out_c - 32.0) / 2.5;
  return (
    <div className="flex h-full flex-col gap-3 overflow-y-auto p-3">
      <div className="flex items-center justify-between border-b border-slate-800 pb-2">
        <span className="text-xs font-semibold tracking-wider text-slate-300">
          {t("telemetryHeader")}
        </span>
        <span className="rounded bg-slate-800 px-2 py-0.5 font-mono text-[11px] tabular-nums text-sky-300">
          {t("tickPrefix")} #{liveCalc.tick} · {t("pueLabel")} {current.pue.toFixed(2)}
        </span>
      </div>

      {/* Live 10 Hz Computation Readout */}
      <div className="rounded-lg border border-sky-500/30 bg-slate-900/90 p-2.5 font-mono text-[10px]">
        <div className="mb-1.5 flex items-center justify-between text-sky-300">
          <span className="flex items-center gap-1.5 font-sans text-[11px] font-semibold">
            <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-emerald-400" />
            {t("liveKernelTitle")}
          </span>
          <span className="tabular-nums text-emerald-300">
            {(liveCalc.live_pps / 1000).toFixed(1)} kpps
          </span>
        </div>
        <div className="space-y-1 text-slate-300 tabular-nums">
          <div className="flex justify-between">
            <span className="text-slate-400">{t("kernelRxCap")}</span>
            <span>
              {liveCalc.a2_rx_gbps.toFixed(2)}G / 1.50G →{" "}
              <span className={current.packet_loss_pct > 2 ? "text-red-400" : "text-emerald-400"}>
                {current.packet_loss_pct.toFixed(2)}%
              </span>
            </span>
          </div>
          <div className="flex justify-between">
            <span className="text-slate-400">{t("kernelThermal")}</span>
            <span>
              {liveCalc.a2_power_kw.toFixed(2)}kW →{" "}
              <span className={liveCalc.a2_temp_out_c >= 33.8 ? "text-red-400" : "text-sky-300"}>
                {liveCalc.a2_temp_out_c.toFixed(1)}°C
              </span>{" "}
              ({t("kernelB3Ref")} {liveCalc.b3_temp_out_c.toFixed(1)}°C)
            </span>
          </div>
          <div className="flex justify-between border-t border-slate-800/80 pt-1">
            <span className="text-slate-400">{t("kernelJointCost")}</span>
            <span className={jointCost > 0.35 ? "font-semibold text-red-400" : "font-semibold text-emerald-400"}>
              {jointCost.toFixed(3)}
            </span>
          </div>
        </div>
      </div>

      <MetricLineChart
        title={t("chartThroughput")}
        valueText={`${current.throughput_gbps.toFixed(2)} Gbps`}
        subText={t("chartThroughputSub")}
        color="#38bdf8"
        timestamps={timestamps}
        values={history.map((p) => p.throughput_gbps)}
      />
      <MetricLineChart
        title={t("chartLatency")}
        valueText={`${current.latency_ms.toFixed(2)} ms`}
        subText={t("chartLatencySub")}
        color="#10b981"
        timestamps={timestamps}
        values={history.map((p) => p.latency_ms)}
      />
      <MetricLineChart
        title={t("chartLoss")}
        valueText={`${current.packet_loss_pct.toFixed(2)}%`}
        subText={current.packet_loss_pct > 2 ? t("chartLossAnomaly") : t("chartLossHealthy")}
        color={current.packet_loss_pct > 2 ? "#ef4444" : "#f59e0b"}
        timestamps={timestamps}
        values={history.map((p) => p.packet_loss_pct)}
      />
      <MetricLineChart
        title={t("chartRules")}
        valueText={`${current.active_rules}`}
        subText={`${t("flowBreakdownPolicy")} ${
          flowRules.filter((r) => r.status === "mitigation").length
        } / ${t("flowBreakdownBase")} ${
          flowRules.filter((r) => r.status === "base").length
        } · ${t("chartRulesSub")}`}
        color="#a855f7"
        timestamps={timestamps}
        values={history.map((p) => p.active_rules)}
      />
    </div>
  );
}
