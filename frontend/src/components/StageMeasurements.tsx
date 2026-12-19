import { StageNumber } from "./StageNumber";
import { Activity } from "lucide-react";
import type { StageFrame } from "../types/protocol";
import { ResponseTradeoff, type ResponseKind } from "./ResponseTradeoff";

type Reading = {
  label: string;
  value: number | null | undefined;
  unit: string;
  digits: number;
};

function Readings({ readings }: {readings: Reading[]}) {
  return <dl className="gs-readings">
    {readings.map(({ label, value, unit, digits }, i) => {
      const available = value != null && Number.isFinite(value);
      return <div key={label}>
        <dt>{label}</dt>
        <dd className={available ? "" : "gs-reading-missing"}>
          {available ? <>
            <StageNumber text={value.toFixed(digits)} delay={i * 45}/><small>{unit}</small>
          </> : "未测得"}
        </dd>
      </div>;
    })}
  </dl>;
}

export function StageMeasurements({ frame, response, result, modelUpstream, modelScrub, modelMeter }: {
  frame: StageFrame; response?: ResponseKind | null; result?: string; modelUpstream?: number | null;
  modelScrub?: number | null; modelMeter?: number | null;
}) {
  const {source, vm_network: sample, recorded_network: recorded, vm_evidence: evidence} = frame;
  const saved = source === "vm-recorded";
  const isolated = source === "vm";
  if (!response && !(saved ? recorded : isolated ? evidence : sample)) return null;

  const pathLabel = sample?.status === "measured"
    ? (sample.probe_path === "h1 → h4"
      ? "A1 源机 → A2 同柜对照主机"
      : sample.probe_path === "h1 → h3"
        ? "A1 源机 → A2 核心业务主机"
        : (sample.probe_path ?? "A1 源机 → A2 核心业务主机"))
    : "A1 源机 → A2 核心业务主机";

  const readings: Reading[] = response ? [] : saved ? [
    {label:recorded?.loss_window_rounds ? `近 ${recorded.loss_window_rounds} 轮最高丢包` : "探测丢包率", value:recorded?.loss_pct, unit:"%", digits:2},
    {label:"往返时延", value:recorded?.rtt_ms, unit:"ms", digits:2},
    {label:"端口转发速率", value:recorded?.throughput_mbps, unit:"Mbps", digits:3},
    {label:"采集流表", value:recorded?.flow_count, unit:"条", digits:0},
  ].filter(r => r.value != null) : sample?.status === "measured" ? [
    {label:`${pathLabel} 探测丢包`, value:sample.loss_pct, unit:"%", digits:2},
    {label:`${pathLabel} 往返时延`, value:sample.rtt_ms, unit:"ms", digits:2},
    ...(source === "vm-live" ? [{label:"A2 交换机 3 号口转发速率", value:sample.forward_mbps, unit:"Mbps", digits:3}] : []),
    {label:"采集流表", value:sample.flow_count, unit:"条", digits:0},
  ] : [];

  const date = sample?.status === "measured" ? new Date(sample.received_at) : null;
  const received = date && Number.isFinite(date.getTime())
    ? new Intl.DateTimeFormat("zh-CN", {timeZone:"Asia/Shanghai", dateStyle:"short", timeStyle:"medium"}).format(date)
    : null;
  const vmUnavailable = Boolean(sample && sample.status !== "measured" && !saved && !isolated);

  return <aside className={`gs-measurements${!response && readings.length <= 1 ? " gs-measurements-compact" : ""}`} aria-label={response ? "处置代价与业务结果" : "网络测量"}>
    <div className="gs-measurement-head">
      <span><Activity size={16} aria-hidden="true"/>{response ? "本轮处置" : isolated ? "OVS 防御验证" : "网络测量"}</span>
    </div>
    {response && <div className="gs-measurement-meta border-b border-[#244653]">
      <ResponseTradeoff kind={response} limits={recorded} recorded={saved} result={result}
        modelUpstream={modelUpstream} modelScrub={modelScrub} modelMeter={modelMeter}/>
    </div>}
    {readings.length > 0 && <Readings readings={readings}/>}
    {evidence && isolated && <details className="gs-measurement-evidence">
      <summary>查看虚拟机返回的证据</summary>
      <pre>{JSON.stringify(evidence, null, 2)}</pre>
    </details>}
    {vmUnavailable && <p className="gs-measurement-meta">{sample?.status === "offline" ? "虚拟机未响应" : "暂无有效探测数据"}</p>}
    {saved && frame.recorded_run && <div className="gs-measurement-meta">快照 ID · <code title={frame.recorded_run}>{frame.recorded_run}</code></div>}
    {isolated && <div className="gs-measurement-meta">隔离网桥 · 不代表业务恢复</div>}
    {!saved && !isolated && sample?.status === "measured" && (
      <div className="gs-measurement-meta">
        {sample.scenario} · {source === "vm-live" ? "已保存样本" : "独立样本，非本场处置结果"}
        {received && <time dateTime={sample.received_at}>接收于 {received}（UTC+8）</time>}
      </div>
    )}
  </aside>;
}
