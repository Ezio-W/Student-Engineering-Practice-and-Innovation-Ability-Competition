import type { BusinessLoad, PolicyState, ShapingLimits } from "../types/protocol";

export type ResponseKind = "meter" | "scrub" | "hybrid" | "isolate" | "reroute";

export function responseKind(p: PolicyState): ResponseKind | null {
  if (p.hybrid_guard) return "hybrid";
  if (p.divert_scrubber) return "scrub";
  if (p.micro_segmentation) return "isolate";
  if (p.dynamic_reroute) return "reroute";
  return p.meter_rate_gbps != null ? "meter" : null;
}

export function ResponseTradeoff({ kind, limits, businessLoad, modelUpstream, modelScrub, modelMeter, recorded, lang = "zh", result }: {
  kind: ResponseKind;
  limits?: ShapingLimits;
  businessLoad?: BusinessLoad | null;
  modelUpstream?: number | null;
  modelScrub?: number | null;
  modelMeter?: number | null;
  recorded?: boolean;
  lang?: "zh" | "en";
  result?: string;
}) {
  const zh = lang === "zh";
  const [cost, purpose] = {
    meter: zh ? ["h3 的可用带宽上限降低", "缓解拥塞，不动用 B3"]
      : ["Less bandwidth headroom for h3", "Ease congestion without using B3"],
    scrub: zh ? ["占用 B3 的清洗资源", "把异常流量从业务主机旁移开"]
      : ["Uses B3 scrubbing capacity", "Divert abnormal traffic away from the server"],
    hybrid: zh ? ["B4 接入 Spine 的入口丢弃超额流量", "保护正常业务，不把负载转给 B3"]
      : ["Excess traffic dropped at the B4-facing Spine ingress", "Protect business traffic without using B3"],
    isolate: zh ? ["限制 h3 对外访问", "阻断异常访问，保留同柜 h4 的业务"]
      : ["Restricts outbound access from h3", "Block abnormal access while preserving service on h4"],
    reroute: zh ? ["动用备用核心 Spine‑2，冗余减少", "让业务绕过故障的 Spine‑1"]
      : ["Uses spare core Spine‑2, reducing redundancy", "Route business traffic around the failed Spine‑1"],
  }[kind];
  const cap = limits?.border_ingress_cap_mbps;
  const upstream = cap != null ? `B4 → sp1-eth5 / sp2-eth5 · ${cap.toFixed(3)} Mbps ${zh ? "/ 端口" : "/ port"}`
    : modelUpstream != null ? `${zh ? "模型总上限" : "Model total"} ${modelUpstream.toFixed(3)} Gbps`
    : null;
  const egress = limits?.h3_egress_cap_mbps;
  const nominal = limits?.h3_nominal_cap_mbps;
  const meterAction = egress != null ? `s2-eth3 → h3 · ${zh ? "总流量上限" : "total cap"} ${egress.toFixed(3)} Mbps`
    : modelMeter != null ? `${modelMeter.toFixed(2)} Gbps · ${zh ? "模型上限" : "model cap"}` : null;
  const action = {
    meter: zh ? "本地 Meter 限流" : "Local Meter shaping",
    scrub: zh ? "将异常流量牵引至 B3" : "Divert abnormal traffic to B3",
    hybrid: zh ? "限制从 B4 进入 Spine 的测试流量" : "Limit test traffic entering Spine from B4",
    isolate: zh ? "隔离 A2 的 3 号接入口" : "Isolate A2 access port 3",
    reroute: zh ? "切换到 B2 的 Spine‑2" : "Switch to Spine‑2 in B2",
  }[kind];
  const actionReading = kind === "meter" ? meterAction : kind === "hybrid" ? upstream : null;
  const drops = limits?.border_policer_drop_pps;
  const dropReading = drops == null ? null
    : `${zh ? "实测丢弃" : "Measured drops"} ${drops.toLocaleString(zh ? "zh-CN" : "en-US", {maximumFractionDigits: 1})} ${zh ? "包/秒" : "pps"}`;
  const quantitative = {
    meter: egress != null && nominal != null ? (
      <span className="inline-flex flex-wrap items-baseline gap-x-2">
        <s className="text-slate-400" aria-label={zh ? `标称上限 ${nominal.toFixed(3)} Mbps` : `Nominal cap ${nominal.toFixed(3)} Mbps`}>{nominal.toFixed(3)}</s>
        <span aria-hidden="true" className="text-slate-400">→</span>
        <strong className="font-semibold">{egress.toFixed(3)} Mbps</strong>
      </span>
    ) : null,
    scrub: limits?.scrub_rx_mbps != null
      ? `${limits.scrub_rx_mbps.toFixed(2)} Mbps · ${zh ? "B3 实收" : "received at B3"}`
      : modelScrub != null ? `${modelScrub.toFixed(2)} Gbps · ${zh ? "模型清洗流量" : "modeled scrubbed traffic"}` : null,
    hybrid: dropReading,
    isolate: zh ? "1 台主机 · A2 的 3 号接入口" : "1 host · A2 access port 3",
    reroute: zh ? "1 主用 + 1 备用 → 仅 1 台可用" : "1 active + 1 spare → only 1 available",
  }[kind];
  return <dl className="response-tradeoff grid grid-cols-1 gap-x-4 gap-y-2 text-xs md:grid-cols-3">
    <div className="min-w-0">
      <dt className="text-[10px] text-slate-400">{zh ? "处理动作" : "Action"}</dt>
      <dd className="mt-0.5 font-medium text-slate-100">{action}</dd>
      {(kind === "meter" || kind === "hybrid") && <dd className="mt-0.5 font-mono tabular-nums text-sky-300">
        {actionReading ?? (recorded ? (zh ? "快照未记录" : "Not recorded") : (zh ? "限速未确认" : "Cap not confirmed"))}
      </dd>}
      {kind === "meter" && cap != null && <dd className="mt-0.5 text-slate-400">{upstream}</dd>}
      {(kind === "meter" || kind === "hybrid") && limits?.border_offered_mbps != null && <dd className="mt-0.5 text-slate-400">
        {zh ? "限速前实测" : "Measured before limiting"} <span className="font-mono tabular-nums">{limits.border_offered_mbps.toFixed(2)} Mbps</span>
      </dd>}
    </div>
    <div className="min-w-0 md:border-l md:border-slate-800 md:pl-3">
      <dt className="text-[10px] text-slate-400">{zh ? "处置代价" : "Trade-off"}</dt>
      <dd className="mt-0.5 font-medium text-amber-200">{cost}</dd>
      <dd className={`mt-0.5 font-mono tabular-nums ${quantitative ? "text-sky-300" : "text-slate-400"}`}>
        {quantitative ?? (recorded ? (zh ? "快照未记录" : "Not recorded") : kind === "hybrid"
          ? (zh ? "入口丢弃量未测得" : "Ingress drop count unavailable") : (zh ? "暂无读数" : "No reading"))}
      </dd>
      {(kind === "meter" || kind === "hybrid") && (dropReading || kind === "hybrid") && (
        <dd className="mt-0.5 text-slate-300">
          {zh ? "sp1-eth5 / sp2-eth5 · 两口合计" : "sp1-eth5 / sp2-eth5 · combined"}
          {kind === "meter" && <> · {dropReading}</>}
        </dd>
      )}
      {kind === "meter" && businessLoad?.baseline_mbps != null && businessLoad.after_mbps != null &&
        <dd className="mt-0.5 text-slate-300">{zh ? "最高达标吞吐（所测负载）" : "Best passing goodput (tested loads)"}{" "}
          <strong className="font-mono text-sky-300">{businessLoad.baseline_mbps.toFixed(2)} → {businessLoad.after_mbps.toFixed(2)} Mbps</strong>
        </dd>}
    </div>
    <div className="min-w-0 md:border-l md:border-slate-800 md:pl-3">
      <dt className="text-[10px] text-slate-400">{result ? (zh ? "业务结果" : "Business outcome") : (zh ? "保护目标" : "Protection goal")}</dt>
      <dd className="mt-0.5 font-medium text-slate-100">{result ?? purpose}</dd>
      {kind !== "isolate" && businessLoad?.offered_mbps != null && businessLoad.received_mbps != null &&
        <dd className="mt-0.5 text-slate-300">{zh ? "业务发送 → 实收" : "Sent → received"}{" "}
          <span className="font-mono">{businessLoad.offered_mbps.toFixed(2)} → {businessLoad.received_mbps.toFixed(2)} Mbps</span>
        </dd>}
      {businessLoad?.profile === "capacity" && <dd className="mt-0.5 text-sky-300">
        {zh ? "容量验证" : "Capacity check"} · {businessLoad.progress ?? 0}/{businessLoad.total_rounds}
      </dd>}
    </div>
  </dl>;
}
