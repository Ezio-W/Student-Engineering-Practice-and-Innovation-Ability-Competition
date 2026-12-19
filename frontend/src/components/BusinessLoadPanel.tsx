import { useState } from "react";
import type { BusinessLoad } from "../types/protocol";

export function BusinessLoadPanel({load, connected, baselineMode, meterMode, scanMode, lang}: {
  load: BusinessLoad | null | undefined;
  connected: boolean;
  baselineMode: boolean;
  meterMode: boolean;
  scanMode: boolean;
  lang: "zh" | "en";
}) {
  const zh = lang === "zh";
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(false);
  if (!load) return null;
  const running = load.profile === "capacity";
  const hasBaseline = load.baseline_mbps != null;
  const canTest = baselineMode || (meterMode && hasBaseline);
  async function select(profile: BusinessLoad["profile"] | "cancel") {
    setBusy(true);
    setError(false);
    try {
      const res = await fetch("/api/command", {
        method: "POST", headers: {"Content-Type": "application/json"},
        body: JSON.stringify({action: "set_business_profile", params: {profile}}),
      });
      if (!res.ok) setError(true);
    } catch {
      setError(true);
    } finally {
      setBusy(false);
    }
  }
  const button = "rounded-md border border-slate-700 px-2 py-1.5 text-xs font-medium aria-pressed:border-sky-400 aria-pressed:bg-sky-950 disabled:opacity-40";
  const profileButton = "min-h-12 w-full rounded-lg border border-slate-700 px-3 py-2 text-base font-semibold aria-pressed:border-sky-400 aria-pressed:bg-sky-950 disabled:opacity-40";
  return <section className="mt-3 rounded-xl border border-slate-800 bg-slate-900/80 p-3.5">
    <h2 className="mb-2 text-xs font-medium text-slate-300">{zh ? "正常业务需求 · h1→h3" : "Business demand · h1→h3"}</h2>
    <div className="grid grid-cols-2 gap-2">
      <button className={profileButton} disabled={!connected || busy} aria-pressed={load.profile === "daily"}
        onClick={() => void select(running ? "cancel" : "daily")}>{running ? (zh ? "停止测试" : "Stop test") : (zh ? "日常" : "Daily")}</button>
      <button className={profileButton} disabled={!connected || busy || running || !load.peak_available || scanMode}
        aria-pressed={load.profile === "peak"} onClick={() => void select("peak")}>{zh ? "高峰" : "Peak"}</button>
    </div>
    <details className="mt-2 text-xs text-slate-400" open={running || undefined}>
      <summary>{zh ? "容量验证" : "Capacity check"}</summary>
      <button className={`${button} mt-2`} disabled={!connected || busy || running || !canTest}
        onClick={() => void select("capacity")}>
        {baselineMode ? (zh ? "测无故障基线" : "Measure baseline") : (zh ? "测 Meter 后容量" : "Measure with Meter")}
      </button>
      <p className="mt-1">{zh ? "每个负载测 3 轮：丢包 ≤6%、往返时延 ≤10 ms。" : "3 rounds per load: loss ≤6%, RTT ≤10 ms."}</p>
      {!hasBaseline && !baselineMode && <p className="mt-1">{zh ? "请先在无故障状态测基线。" : "Measure the baseline with no fault first."}</p>}
    </details>
    <p role="status" className="mt-2 text-xs text-slate-300">
      {error ? (zh ? "设置未成功，请检查场景或 VM 连接。" : "Change rejected; check the scenario or VM.")
        : running ? `${zh ? "测量中" : "Measuring"} · ${load.progress ?? 0}/${load.total_rounds ?? "—"}`
        : load.status === "done" ? (zh ? "测量完成，已恢复业务档位。" : "Complete; previous load restored.")
        : load.status === "no_pass" ? (zh ? "没有达标负载。" : "No tested load met the target.")
        : load.status !== "idle" ? (zh ? "验证未完成，请保持工况不变后重试。" : "Test incomplete; retry under stable conditions.")
        : hasBaseline ? `${zh ? "基线达标吞吐" : "Baseline goodput"} ${load.baseline_mbps!.toFixed(2)} Mbps` : ""}
    </p>
  </section>;
}
