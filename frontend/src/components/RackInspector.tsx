import { useI18n } from "../i18n/i18n";
import type { DeviceUnit, FlowRule, RackInfo } from "../types/protocol";

interface Props {
  rack: RackInfo;
  flowRules: FlowRule[];
  onClose: () => void;
}

function statusPillClass(status: string): string {
  switch (status) {
    case "attack":
      return "border-red-500/60 bg-red-950/70 text-red-300";
    case "isolated":
      return "border-amber-500/60 bg-amber-950/70 text-amber-300";
    case "warning":
      return "border-purple-500/60 bg-purple-950/70 text-purple-300";
    case "down":
      return "border-slate-500/60 bg-slate-800 text-slate-400";
    default:
      return "border-emerald-500/50 bg-emerald-950/60 text-emerald-300";
  }
}

function formatFlowRuleLabel(cookie: string, priority: number): string {
  const names: Record<string, string> = {
    "0x3eb": "端口微隔离阻断策略",
    "0x3ed": "防热乒乓削峰策略",
    "0x3e9": "B3 清洗牵引策略",
    "0x3ea": "本地端口限流策略",
    "0x3ec": "Spine-2 备用切换策略",
    "0x10": "基础业务转发规则",
    "0x0": "默认兜底转发规则",
  };
  const label = names[cookie] ?? "自定义流表策略";
  return `${label} · 优先级 ${priority}`;
}

export function RackInspector({ rack, flowRules }: Props) {
  const { t } = useI18n();

  const getRoleDesc = (dev: DeviceUnit): string => {
    if (dev.role === "leaf") return t("roleLeaf");
    if (dev.role === "spine") return t("roleSpine");
    if (dev.role === "scrubber") return t("roleScrubber");
    if (dev.role === "border") return t("roleBorder");
    if (dev.id === "host3") return t("roleHostTarget");
    if (dev.id === "host4") return t("roleHostControl");
    return t("roleHostNormal");
  };

  return (
    <div className="flex h-full flex-col gap-2 overflow-y-auto p-2">
      <div className="flex items-start justify-between border-b border-slate-800 pb-2">
        <div>
          <div className="flex items-center gap-2">
            <h3 className="font-mono text-sm font-semibold text-slate-100">
              {rack.label} — {t("inspectSuffix")}
            </h3>
            <span className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold uppercase ${statusPillClass(rack.status)}`}>
              {rack.status}
            </span>
          </div>
          <p className="mt-0.5 text-[11px] text-slate-400">
            {t("powerLabel")} {rack.power_kw.toFixed(2)} kW · {t("tempLabel")} {rack.temp_in_c.toFixed(1)}/{rack.temp_out_c.toFixed(1)}°C · {t("pueLabel")} {rack.pue.toFixed(2)}
          </p>
        </div>
      </div>

      <div className="rounded-lg border border-slate-700/80 bg-slate-900/80 p-2">
        <div className="mb-1 flex items-center justify-between">
          <span className="text-xs font-semibold text-slate-200">
            {rack.label} ({t("elevationTitle")})
          </span>
          <span className="font-mono text-[10px] text-slate-400">{t("dcimMapping")}</span>
        </div>

        <div className="space-y-1.5 rounded border border-slate-800 bg-[#0b1120] p-2">
          {rack.devices.map((dev) => (
            <div
              key={dev.id}
              className={`rounded border p-1.5 ${
                dev.status === "attack"
                  ? "border-red-500/70 bg-red-950/30"
                  : dev.status === "isolated"
                    ? "border-amber-500/70 bg-amber-950/30"
                    : "border-slate-700 bg-slate-900/90"
              }`}
            >
              <div className="flex items-center justify-between text-xs">
                <div className="flex items-center gap-2">
                  <span className="rounded bg-slate-800 px-1.5 py-0.5 font-mono text-[10px] text-sky-300">
                    {dev.u_start}U
                  </span>
                  <span className="font-semibold text-slate-100">{dev.id}</span>
                  {dev.ip && <span className="font-mono text-[10px] text-slate-400">{dev.ip}</span>}
                </div>
                <span className={`rounded border px-1.5 py-0.5 font-mono text-[10px] uppercase ${statusPillClass(dev.status)}`}>
                  {dev.status}
                </span>
              </div>

              <div className="mt-0.5 text-[11px] text-slate-300">{getRoleDesc(dev)}</div>

              <div className="mt-0.5 flex justify-between font-mono text-[10px] text-slate-400">
                <span>RX: {dev.rx_gbps.toFixed(2)} Gbps</span>
                <span className={dev.drop_pct > 2 ? "font-semibold text-red-400" : ""}>
                  Drop: {dev.drop_pct.toFixed(1)}%
                </span>
              </div>

              {dev.ports.length > 0 && (
                <div className="mt-1 grid grid-cols-2 gap-1">
                  {dev.ports.map((port) => (
                    <div
                      key={port.id}
                      className={`flex items-center justify-between rounded border px-2 py-1 font-mono text-[10px] ${
                        port.status === "isolated"
                          ? "border-red-500/70 bg-red-950/50 text-red-200"
                          : port.status === "warning"
                            ? "border-amber-500/60 bg-amber-950/40 text-amber-200"
                            : port.status === "down"
                              ? "border-slate-700 bg-slate-800/70 text-slate-500"
                              : "border-slate-700/70 bg-slate-950/60 text-slate-300"
                      }`}
                    >
                      <span>{port.name}</span>
                      <span className="uppercase">{port.status}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          ))}
        </div>
      </div>

      <div className="rounded-lg border border-slate-700/80 bg-slate-900/80 p-2">
        <div className="mb-1 flex items-center justify-between gap-2">
          <span className="text-xs font-semibold text-slate-200">{t("flowTableTitle")}</span>
          <span className="font-mono text-[10px] text-emerald-400">
            {t("flowBreakdownPolicy")}{" "}
            {flowRules.filter((r) => r.status === "mitigation").length} ·{" "}
            {t("flowBreakdownBase")}{" "}
            {flowRules.filter((r) => r.status === "base").length} ·{" "}
            {t("liveRulesCount")}: {flowRules.length}
          </span>
        </div>
        <div className="space-y-1.5">
          {flowRules.map((rule, idx) => (
            <div
              key={`${rule.cookie}-${rule.priority}-${idx}`}
              className={`rounded border p-2 text-[11px] ${
                rule.status === "mitigation"
                  ? "border-red-500/60 bg-red-950/25 text-slate-100"
                  : rule.status === "base"
                    ? "border-emerald-500/30 bg-emerald-950/15 text-slate-200"
                    : "border-slate-700/80 bg-slate-950/70 text-slate-400"
              }`}
            >
              <div className="mb-1 flex items-center justify-between gap-2">
                <span className="truncate text-xs font-semibold text-slate-100">
                  {rule.note || rule.switch_id}
                </span>
                <span
                  className={`shrink-0 rounded px-1.5 py-0.5 font-mono text-[9px] font-semibold ${
                    rule.status === "mitigation"
                      ? "border border-red-500/50 bg-red-500/20 text-red-200"
                      : rule.status === "base"
                        ? "border border-emerald-500/40 bg-emerald-500/15 text-emerald-300"
                        : "border border-slate-600 bg-slate-800 text-slate-400"
                  }`}
                >
                  {rule.status === "mitigation"
                    ? t("flowTierPolicy")
                    : rule.status === "base"
                      ? t("flowTierBase")
                      : t("flowTierMiss")}
                </span>
              </div>
              <div className="flex items-center justify-between font-mono text-[10px] text-slate-400">
                <span title={`OpenFlow cookie=${rule.cookie} priority=${rule.priority}`}>
                  {formatFlowRuleLabel(rule.cookie, rule.priority)}
                </span>
                <span
                  className={
                    rule.status === "mitigation"
                      ? "text-red-300"
                      : rule.status === "base"
                        ? "text-emerald-400"
                        : "text-slate-400"
                  }
                >
                  {rule.packet_count.toLocaleString()} {t("pktsUnit")}
                </span>
              </div>
              <div className="mt-1 break-all font-mono text-sky-300">{rule.match}</div>
              <div className="mt-0.5 font-mono font-semibold text-amber-300">→ {rule.actions}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
}