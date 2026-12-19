import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { METER_LOSS_LIMIT_PCT } from "../types/lossTargets";
import type {
  CommandAction,
  ComparisonMetrics,
  DeviceStatus,
  EventLog,
  FlowRule,
  LinkInfo,
  LinkState,
  LiveComputationStats,
  PortInfo,
  RackInfo,
  ScenarioType,
  SystemSnapshot,
  TelemetryPoint,
  ViewMode,
  WireFlow,
  WireStateData,
} from "../types/protocol";

function mapNodeStatus(s: string): DeviceStatus {
  if (s === "attacked") return "attack";
  if (s === "congested") return "warning";
  if (s === "isolated") return "isolated";
  if (s === "down") return "down";
  return "normal";
}

function mapLinkState(s: string): LinkState {
  if (s === "cleaning") return "diverted";
  if (s === "congested") return "attack";
  if (s === "high") return "warning";
  if (s === "down") return "down";
  return "normal";
}

function formatObj(obj: Record<string, unknown>): string {
  const entries = Object.entries(obj);
  if (entries.length === 0) return "* (table-miss)";
  return entries
    .map(([k, v]) => {
      if (typeof v === "object" && v !== null) {
        return `${k}=${JSON.stringify(v)}`;
      }
      return `${k}=${String(v)}`;
    })
    .join(", ");
}

function formatActions(actions: Record<string, unknown>[]): string {
  if (!actions || actions.length === 0) return "DROP";
  return actions
    .map((act) => {
      if (act.drop) return "DROP";
      if (act.output) return `OUTPUT:${String(act.output)}`;
      if (act.meter_id) return `METER:${String(act.rate_gbps ?? "")}G -> ${String(act.output ?? "")}`;
      if (act.group) return `GROUP:${String(act.group)}`;
      if (act.set_field) return `SET:${JSON.stringify(act.set_field)}`;
      return JSON.stringify(act);
    })
    .join(" | ");
}

function toRackId(shortId: string): string {
  return shortId.startsWith("Rack-") ? shortId : `Rack-${shortId}`;
}

function computeRoomPue(racks: { pue: number; temp_out_c: number }[]): number {
  if (racks.length === 0) return 1.28;
  const maxTemp = Math.max(...racks.map((r) => r.temp_out_c));
  // Moore et al. (USENIX ATC 2005, HP Labs Utility Data Center) CRAC COP curve
  const tSup = Math.max(15.0, 24.0 - Math.max(0.0, maxTemp - 32.5));
  const cop = 0.0068 * tSup * tSup + 0.0008 * tSup + 0.458;
  const roomPue = Math.min(1.9, Math.max(1.2, 1.0 + 1.0 / cop + 0.05));
  return Number(roomPue.toFixed(2));
}

export function useDigitalTwin() {
  const [wireState, setWireState] = useState<WireStateData | null>(null);
  const [wireFlows, setWireFlows] = useState<WireFlow[]>([]);
  const [history, setHistory] = useState<TelemetryPoint[]>([]);
  const [logs, setLogs] = useState<EventLog[]>([]);
  const [viewMode, setViewMode] = useState<ViewMode>(() => {
    try {
      const v = new URLSearchParams(window.location.search).get("view");
      return v === "xray" || v === "thermal" ? v : "physical";
    } catch {
      return "physical";
    }
  });
  const [focusedRack, setFocusedRack] = useState<string | null>(() => {
    try {
      const r = new URLSearchParams(window.location.search).get("rack");
      return r ? toRackId(r) : null;
    } catch {
      return null;
    }
  });
  const [attackRateDraft, setAttackRateDraft] = useState<number>(8.0);
  const [lanPadUrl, setLanPadUrl] = useState<string>("");
  const [connected, setConnected] = useState(false);
  const [livePps, setLivePps] = useState<number>(0);
  const [padJoinedSeq, setPadJoinedSeq] = useState<number>(0);

  const wsRef = useRef<WebSocket | null>(null);
  const retryTimerRef = useRef<number | null>(null);
  const backoffRef = useRef(500);
  const sampleTickRef = useRef(0);

  // Real-time packet-rate calculation refs
  const prevPktTotalRef = useRef<number | null>(null);
  const prevPktTimeRef = useRef<number | null>(null);

  // Live peak & real MTTR stopwatch refs
  const activeBaseFaultRef = useRef<string>("normal");
  const activeFaultKeyRef = useRef<string>("normal");
  const ddosEnteredRegulationRef = useRef<boolean>(false);
  const meterStableSinceRef = useRef<number | null>(null);
  const meterConvergedRef = useRef<boolean>(false);
  const faultStartMsRef = useRef<number | null>(null);
  const frozenMttrRef = useRef<number | null>(null);
  const peakLossRef = useRef<number>(0);
  const peakRttRef = useRef<number>(0);
  const peakTempRef = useRef<number>(32.2);

  const appendLog = useCallback((level: EventLog["level"], message: string) => {
    const ts = new Date().toLocaleTimeString("en-GB", { hour12: false });
    setLogs((prev) => [
      { id: `${Date.now()}-${Math.random()}`, timestamp: ts, level, message },
      ...prev.slice(0, 19),
    ]);
  }, []);

  const connect = useCallback(() => {
    if (
      wsRef.current &&
      (wsRef.current.readyState === WebSocket.OPEN || wsRef.current.readyState === WebSocket.CONNECTING)
    ) {
      return;
    }

    const proto = window.location.protocol === "https:" ? "wss" : "ws";
    const ws = new WebSocket(`${proto}://${window.location.host}/ws`);
    wsRef.current = ws;

    ws.onopen = () => {
      setConnected(true);
      backoffRef.current = 500;
    };

    ws.onmessage = (event) => {
      try {
        const env = JSON.parse(event.data);
        if (env.type === "state" && env.data) {
          const st = env.data as WireStateData;
          setWireState(st);
          if (st.stage) {
            setHistory([]);
            activeFaultKeyRef.current = "stage";
            return;
          }
          if (st.attack.active && st.attack.intensity_gbps > 0) {
            setAttackRateDraft(st.attack.intensity_gbps);
          }

          // Track real observed fault peaks and live stopwatch MTTR
          const baseFault = st.attack.active
            ? "ddos"
            : st.scan.active
              ? "scan"
              : st.fabric.links_down > 0
                ? "spine"
                : "normal";
          const faultKey =
            baseFault === "ddos"
              ? `ddos:${st.attack.intensity_gbps.toFixed(1)}`
              : baseFault;

          if (baseFault !== activeBaseFaultRef.current) {
            activeBaseFaultRef.current = baseFault;
            ddosEnteredRegulationRef.current = false;
            meterStableSinceRef.current = null;
            meterConvergedRef.current = false;
          }

          if (faultKey !== activeFaultKeyRef.current) {
            activeFaultKeyRef.current = faultKey;
            meterStableSinceRef.current = null;
            meterConvergedRef.current = false;
            if (baseFault === "normal") {
              faultStartMsRef.current = null;
              frozenMttrRef.current = null;
              peakLossRef.current = 0;
              peakRttRef.current = 0;
              peakTempRef.current = 32.2;
            } else {
              faultStartMsRef.current = Date.now();
              frozenMttrRef.current = null;
              peakLossRef.current = st.fabric.loss_pct;
              peakRttRef.current = st.fabric.avg_rtt_ms;
              const a2 = st.racks.find((r) => r.id === "A2");
              peakTempRef.current = a2 ? a2.temp_out_c : 32.2;
            }
          }

          if (baseFault === "ddos" && (st.policies.meter_rate_gbps !== null || st.policies.scrub || st.policies.hybrid_guard)) {
            ddosEnteredRegulationRef.current = true;
          }

          if (baseFault !== "normal") {
            peakLossRef.current = Math.max(peakLossRef.current, st.fabric.loss_pct);
            peakRttRef.current = Math.max(peakRttRef.current, st.fabric.avg_rtt_ms);
            const a2 = st.racks.find((r) => r.id === "A2");
            if (a2) peakTempRef.current = Math.max(peakTempRef.current, a2.temp_out_c);

            const a2Temp = a2 ? a2.temp_out_c : 32.2;
            const b3Rack = st.racks.find((r) => r.id === "B3");
            const b3Temp = b3Rack ? b3Rack.temp_out_c : 30.6;
            const thresh = st.policies.thermal_threshold_c ?? 33.8;
            const b3Overheated = b3Temp >= thresh;
            const a2Overheated = a2Temp >= thresh;
            const meterLoss = st.engine === "mininet" ? st.fabric.business_udp_loss_pct : st.fabric.loss_pct;
            const meterLooksStable =
              baseFault === "ddos" &&
              !st.policies.scrub &&
              !st.policies.hybrid_guard &&
              st.policies.meter_rate_gbps !== null &&
              (st.engine !== "mininet" || st.fabric.h3_egress_cap_mbps != null) &&
              meterLoss != null && meterLoss <= METER_LOSS_LIMIT_PCT &&
              a2Temp < thresh;

            if (meterLooksStable) {
              if (meterStableSinceRef.current === null) {
                meterStableSinceRef.current = Date.now();
              }
            } else {
              meterStableSinceRef.current = null;
            }

            const ddosMeterConverged =
              meterLooksStable &&
              meterStableSinceRef.current !== null &&
              Date.now() - meterStableSinceRef.current >= 2000;
            meterConvergedRef.current = ddosMeterConverged;

            const ddosScrubVerified = st.policies.scrub && st.fabric.loss_pct <= 5.0 && !b3Overheated;
            const ddosHybridVerified = Boolean(st.policies.hybrid_guard) && !a2Overheated && !b3Overheated;
            const spineRerouteVerified = st.policies.reroute && st.fabric.loss_pct <= 5.0;

            const isMitigated =
              (baseFault === "ddos" && (ddosScrubVerified || ddosMeterConverged || ddosHybridVerified)) ||
              (baseFault === "scan" && st.policies.isolate) ||
              (baseFault === "spine" && spineRerouteVerified);

            if (isMitigated && frozenMttrRef.current === null && faultStartMsRef.current !== null) {
              if (
                baseFault === "spine" &&
                st.policies.auto_pilot &&
                typeof st.policies.last_failover_ms === "number"
              ) {
                frozenMttrRef.current = Number((st.policies.last_failover_ms / 1000).toFixed(4));
              } else {
                const rawSec = (Date.now() - faultStartMsRef.current) / 1000;
                frozenMttrRef.current = rawSec < 1.0 ? Number(rawSec.toFixed(3)) : Number(rawSec.toFixed(1));
              }
            }
            if (!isMitigated) {
              frozenMttrRef.current = null;
            }
          }

          // Stream telemetry history at 2.5 Hz (every 2nd tick) so ECharts visibly rolls smoothly
          sampleTickRef.current += 1;
          if (sampleTickRef.current % 2 === 1) {
            const roomPue = computeRoomPue(st.racks);
            const pt: TelemetryPoint = {
              timestamp: new Date().toLocaleTimeString("en-GB", { hour12: false }),
              throughput_gbps: st.fabric.throughput_gbps,
              latency_ms: st.fabric.avg_rtt_ms,
              packet_loss_pct: st.fabric.loss_pct,
              active_rules: st.fabric.flows_active,
              pue: roomPue,
            };
            setHistory((prev) => [...prev.slice(-49), pt]);
          }
        } else if (env.type === "flows" && env.data?.flows) {
          const fl = env.data.flows as WireFlow[];
          setWireFlows(fl);

          // Real-time delta packet rate calculation (packets/sec) without zeroing between VM polls
          const totalPkts = fl.reduce((sum, f) => sum + (f.packet_count || 0), 0);
          const nowMs = Date.now();
          if (prevPktTotalRef.current !== null && prevPktTimeRef.current !== null) {
            const dtSec = (nowMs - prevPktTimeRef.current) / 1000;
            const dPkts = totalPkts - prevPktTotalRef.current;
            if (dPkts > 0 && dtSec > 0.05) {
              const instPps = dPkts / dtSec;
              setLivePps((prev) =>
                prev <= 0 ? Math.round(instPps) : Math.round(prev * 0.6 + instPps * 0.4),
              );
              prevPktTotalRef.current = totalPkts;
              prevPktTimeRef.current = nowMs;
            } else if (dPkts < 0) {
              prevPktTotalRef.current = totalPkts;
              prevPktTimeRef.current = nowMs;
            } else if (dPkts === 0 && dtSec >= 1.5) {
              setLivePps((prev) => (prev > 10 ? Math.round(prev * 0.65) : 0));
              prevPktTimeRef.current = nowMs;
            }
          } else {
            prevPktTotalRef.current = totalPkts;
            prevPktTimeRef.current = nowMs;
          }
        } else if (env.type === "alert" && env.data) {
          const a = env.data;
          appendLog(
            a.cleared ? "success" : a.severity === "critical" ? "critical" : "warning",
            a.cleared ? `[CLEARED] ${a.message}` : a.message,
          );
        } else if (env.type === "ack" && env.data?.message) {
          appendLog("info", env.data.message);
        } else if (env.type === "error" && env.data?.message) {
          appendLog("warning", env.data.message);
        } else if (env.type === "ui_sync" && env.data) {
          if (
            env.data.view_mode === "physical" ||
            env.data.view_mode === "xray" ||
            env.data.view_mode === "thermal"
          ) {
            setViewMode(env.data.view_mode);
          }
          if ("focused_rack" in env.data) {
            setFocusedRack(env.data.focused_rack);
          }
          if (env.data.pad_joined) {
            setPadJoinedSeq((n) => n + 1);
          }
        }
      } catch {
        // Ignore malformed packets
      }
    };

    ws.onclose = () => {
      setConnected(false);
      wsRef.current = null;
      const delay = backoffRef.current;
      backoffRef.current = Math.min(4000, delay * 1.5);
      retryTimerRef.current = window.setTimeout(connect, delay);
    };

    ws.onerror = () => {
      ws.close();
    };
  }, [appendLog]);

  useEffect(() => {
    connect();
    fetch("/api/health")
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => {
        if (data?.lan_ips?.length) {
          setLanPadUrl(`http://${data.lan_ips[0]}:5173/pad`);
        }
      })
      .catch(() => {});

    fetch("/api/state")
      .then((r) => (r.ok ? r.json() : null))
      .then((st) => {
        if (st?.fabric) {
          const wire = st as WireStateData;
          setWireState((prev) => prev ?? wire);
          const roomPue = computeRoomPue(wire.racks);
          const pt: TelemetryPoint = {
            timestamp: new Date().toLocaleTimeString("en-GB", { hour12: false }),
            throughput_gbps: wire.fabric.throughput_gbps,
            latency_ms: wire.fabric.avg_rtt_ms,
            packet_loss_pct: wire.fabric.loss_pct,
            active_rules: wire.fabric.flows_active,
            pue: roomPue,
          };
          setHistory((prev) => (prev.length === 0 ? [pt] : prev));
        }
      })
      .catch(() => {});

    fetch("/api/flows")
      .then((r) => (r.ok ? r.json() : null))
      .then((fl) => {
        if (Array.isArray(fl)) {
          setWireFlows((prev) => (prev.length ? prev : (fl as WireFlow[])));
        }
      })
      .catch(() => {});

    const onVis = () => {
      if (document.visibilityState === "visible") {
        if (!wsRef.current || wsRef.current.readyState !== WebSocket.OPEN) {
          connect();
        }
      }
    };
    document.addEventListener("visibilitychange", onVis);
    return () => {
      document.removeEventListener("visibilitychange", onVis);
      if (retryTimerRef.current) window.clearTimeout(retryTimerRef.current);
      wsRef.current?.close();
    };
  }, [connect]);

  const sendWireCommand = useCallback(async (action: string, params: Record<string, unknown> = {}) => {
    const envelope = {
      v: 1,
      type: "command",
      ts: Date.now(),
      seq: 0,
      data: { action, params },
    };
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify(envelope));
      return;
    }
    await fetch("/api/command", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ action, params }),
    });
  }, []);

  const sendUiSync = useCallback((data: Record<string, unknown>) => {
    if (wsRef.current && wsRef.current.readyState === WebSocket.OPEN) {
      wsRef.current.send(JSON.stringify({ type: "ui_sync", data }));
    }
  }, []);

  const notifyPadJoined = useCallback(() => {
    sendUiSync({ pad_joined: true });
  }, [sendUiSync]);

  const sendCommand = useCallback(
    async (action: CommandAction, value: unknown = null) => {
      if (action === "set_view_mode") {
        const mode: ViewMode =
          value === "xray" ? "xray" : value === "thermal" ? "thermal" : "physical";
        setViewMode(mode);
        sendUiSync({ view_mode: mode });
        return;
      }
      if (action === "focus_rack") {
        const target = value ? toRackId(String(value)) : null;
        setFocusedRack(target);
        sendUiSync({ focused_rack: target });
        return;
      }
      if (action === "reset") {
        setFocusedRack(null);
        sendUiSync({ focused_rack: null });
        await sendWireCommand("reset", {});
        return;
      }
      if (action === "set_rack_cooling") {
        const p = (value ?? {}) as { rack?: string; airflow_scale?: number };
        await sendWireCommand("set_rack_cooling", {
          rack: p.rack ?? "B3",
          airflow_scale: Number(p.airflow_scale ?? 1.0),
        });
        return;
      }
      if (action === "inject_scenario") {
        const sc = String(value || "normal");
        if (sc === "normal") {
          setFocusedRack(null);
          sendUiSync({ focused_rack: null });
          await sendWireCommand("reset", {});
        } else {
          // Reset stopwatch & peak metrics immediately on every fresh scenario click
          faultStartMsRef.current = Date.now();
          frozenMttrRef.current = null;
          meterStableSinceRef.current = null;
          meterConvergedRef.current = false;
          ddosEnteredRegulationRef.current = false;
          peakLossRef.current = 0;
          peakRttRef.current = 0;
          if (sc === "ddos") {
            setFocusedRack("Rack-A2");
            sendUiSync({ focused_rack: "Rack-A2" });
            await sendWireCommand("inject_ddos", { target_rack: "A2", intensity_gbps: attackRateDraft });
          } else if (sc === "east_west_scan") {
            setFocusedRack("Rack-A2");
            sendUiSync({ focused_rack: "Rack-A2" });
            await sendWireCommand("inject_scan", { src_host: "host3" });
          } else if (sc === "spine_failure") {
            setFocusedRack("Rack-B1");
            sendUiSync({ focused_rack: "Rack-B1" });
            await sendWireCommand("inject_link_failure", { link: "spine1" });
          }
        }
        return;
      }
      if (action === "set_attack_rate") {
        const gbps = Number(value);
        setAttackRateDraft(gbps);
        faultStartMsRef.current = Date.now();
        frozenMttrRef.current = null;
        meterStableSinceRef.current = null;
        meterConvergedRef.current = false;
        peakLossRef.current = 0;
        peakRttRef.current = 0;
        await sendWireCommand("inject_ddos", { target_rack: "A2", intensity_gbps: gbps });
        return;
      }
      if (action === "set_meter_limit") {
        const rate = value === null ? null : Number(value);
        await sendWireCommand("set_meter_rate", { rate_gbps: rate });
        return;
      }
      if (action === "toggle_scrubber") {
        await sendWireCommand("mitigate_scrub", { enabled: Boolean(value) });
        return;
      }
      if (action === "toggle_micro_segmentation") {
        setFocusedRack("Rack-A2");
        sendUiSync({ focused_rack: "Rack-A2" });
        await sendWireCommand("micro_isolate", { enabled: Boolean(value) });
        return;
      }
      if (action === "toggle_dynamic_reroute") {
        await sendWireCommand("enable_reroute", { enabled: Boolean(value) });
        return;
      }
      if (action === "set_engine") {
        await sendWireCommand("set_engine", { engine: String(value || "sim") });
        return;
      }
      if (action === "set_auto_pilot") {
        if (typeof value === "object" && value !== null) {
          const obj = value as { enabled?: boolean; predictive_mode?: boolean };
          await sendWireCommand("set_auto_pilot", {
            enabled: Boolean(obj.enabled ?? true),
            ...(obj.predictive_mode !== undefined
              ? { predictive_mode: Boolean(obj.predictive_mode) }
              : {}),
          });
        } else {
          await sendWireCommand("set_auto_pilot", { enabled: Boolean(value) });
        }
        return;
      }
      if (action === "set_predictive_mode") {
        await sendWireCommand("set_auto_pilot", {
          enabled: true,
          predictive_mode: Boolean(value),
        });
      }
    },
    [attackRateDraft, sendUiSync, sendWireCommand],
  );

  const snapshot: SystemSnapshot | null = useMemo(() => {
    if (!wireState) return null;

    const st = wireState;
    const nodeRackMap: Record<string, string> = {};
    for (const n of st.nodes) {
      nodeRackMap[n.id] = toRackId(n.rack);
    }

    let active_scenario: ScenarioType = "normal";
    if (st.attack.active) active_scenario = "ddos";
    else if (st.scan.active) active_scenario = "east_west_scan";
    else if (st.fabric.links_down > 0) active_scenario = "spine_failure";

    const racks: RackInfo[] = st.racks.map((r, idx) => {
      const rackId = toRackId(r.id);
      const row = r.id.startsWith("A") ? "A" : "B";
      const col = Number(r.id.slice(1)) || idx + 1;

      const rackNodes = st.nodes
        .filter((n) => n.rack === r.id)
        .sort((a, b) => b.u - a.u);

      const leafHosts = rackNodes.filter((n) => n.kind === "host");
      const devices = rackNodes.map((n) => {
        const ports: PortInfo[] = [];
        if (n.kind === "leaf") {
          ports.push(
            {
              id: `${n.id}-sp1`,
              name: `${n.id}-sp1`,
              status: st.fabric.links_down > 0 && !st.policies.reroute ? "down" : "up",
              rx_gbps: Number((n.rx_gbps * 0.5).toFixed(2)),
              tx_gbps: Number((n.tx_gbps * 0.5).toFixed(2)),
              drop_pct: 0,
              connected_to: "spine1",
            },
            {
              id: `${n.id}-sp2`,
              name: `${n.id}-sp2`,
              status: "up",
              rx_gbps: Number((n.rx_gbps * 0.5).toFixed(2)),
              tx_gbps: Number((n.tx_gbps * 0.5).toFixed(2)),
              drop_pct: 0,
              connected_to: "spine2",
            },
          );
          for (const h of leafHosts) {
            const portName = h.port || `${n.id}-${h.id}`;
            const pStatus =
              h.status === "isolated"
                ? "isolated"
                : h.status === "attacked" || h.status === "congested"
                  ? "warning"
                  : "up";
            ports.push({
              id: portName,
              name: portName,
              status: pStatus,
              rx_gbps: h.rx_gbps,
              tx_gbps: h.tx_gbps,
              drop_pct: h.drop_pct,
              connected_to: h.id,
            });
          }
        }
        return {
          id: n.id,
          name: `${n.id} (${n.u}U)`,
          role: n.kind,
          u_start: n.u,
          u_height: n.kind === "host" ? 2 : 1,
          ip: n.ip || "",
          status: mapNodeStatus(n.status),
          rx_gbps: n.rx_gbps,
          drop_pct: n.drop_pct,
          ports,
        };
      });

      let rackStatus: DeviceStatus = "normal";
      let badgeKey = "";
      if (devices.some((d) => d.status === "attack")) rackStatus = "attack";
      else if (devices.some((d) => d.status === "isolated")) rackStatus = "isolated";
      else if (devices.some((d) => d.status === "down")) rackStatus = "down";
      else if (devices.some((d) => d.status === "warning")) rackStatus = "warning";

      const thresh = st.policies.thermal_threshold_c ?? 33.8;
      if (rackId === "Rack-A2") {
        if (st.attack.active && st.policies.hybrid_guard) {
          rackStatus = "warning";
          badgeKey = "badgeHybridProtected";
        } else if (st.attack.active && !st.policies.scrub) {
          badgeKey = "badgeDdos";
        } else if (st.attack.active && st.policies.scrub) {
          badgeKey = "badgeProtected";
        } else if (st.scan.active && !st.policies.isolate) {
          badgeKey = "badgeScan";
        } else if (st.scan.active && st.policies.isolate) {
          badgeKey = "badgeIsolated";
        }
        if (r.temp_out_c >= thresh) rackStatus = "attack";
      } else if (rackId === "Rack-A3" && st.scan.active && !st.policies.isolate) {
        rackStatus = "warning";
        badgeKey = "badgeScanTarget";
      } else if (rackId === "Rack-B1") {
        badgeKey = st.fabric.links_down > 0 ? "badgeLinkDown" : "badgeSpine1";
      } else if (rackId === "Rack-B2") {
        badgeKey = st.policies.reroute ? "badgeFailover" : "badgeSpine2";
        if (st.policies.reroute) rackStatus = "warning";
      } else if (rackId === "Rack-B3") {
        if (r.temp_out_c >= thresh) {
          rackStatus = "attack";
          badgeKey = "badgeThermalPingPong";
        } else if (st.attack.active && st.policies.scrub) {
          rackStatus = "warning";
          badgeKey = "badgeScrubbing";
        } else {
          badgeKey = "badgeScrubber";
        }
      } else if (rackId === "Rack-B4") {
        badgeKey = "badgeEdge";
        if (st.attack.active && !st.policies.scrub && !st.policies.hybrid_guard) rackStatus = "warning";
      }

      return {
        id: rackId,
        shortId: r.id,
        label: rackId,
        row,
        col,
        role: r.role,
        status: rackStatus,
        badgeKey,
        power_kw: r.power_kw,
        temp_in_c: r.temp_in_c,
        temp_out_c: r.temp_out_c,
        pue: r.pue,
        devices,
      };
    });

    const links: LinkInfo[] = st.links
      .filter((l) => !l.a.startsWith("host") && !l.b.startsWith("host"))
      .map((l) => {
        const srcRack = nodeRackMap[l.a] || "Rack-B4";
        const dstRack = nodeRackMap[l.b] || "Rack-A1";
        let state = mapLinkState(l.state);
        if (st.attack.active && !st.policies.scrub && !st.policies.hybrid_guard && (l.b === "leaf2" || l.a === "leaf2")) {
          state = "attack";
        } else if (st.attack.active && st.policies.hybrid_guard && (l.b === "leaf2" || l.a === "leaf2")) {
          state = "diverted";
        }
        const kind =
          l.b === "scrubber" || l.a === "scrubber"
            ? "scrubber"
            : l.a === "border" || l.b === "border"
              ? "edge"
              : "spine_leaf";
        return {
          id: l.id,
          source_rack: srcRack,
          target_rack: dstRack,
          source_node: l.a,
          target_node: l.b,
          utilization_pct: l.util_pct,
          state,
          kind,
        };
      });

    if (st.scan.active && !st.policies.isolate) {
      links.push({
        id: "ew-scan-a2-a3",
        source_rack: "Rack-A2",
        target_rack: "Rack-A3",
        source_node: "host3",
        target_node: "host5",
        utilization_pct: 68.0,
        state: "scan",
        kind: "east_west",
      });
    }

    const flow_rules: FlowRule[] = wireFlows
      .map((f) => {
        const isMitigation =
          f.cookie.startsWith("0x3e") ||
          (f.cookie !== "0x10" && f.cookie !== "0x0" && f.priority > 0);
        const status: FlowRule["status"] = isMitigation
          ? "mitigation"
          : f.priority === 0
            ? "miss"
            : "base";
        const swFromMatch =
          typeof f.match.switch === "string" ? f.match.switch : null;
        return {
          switch_id:
            swFromMatch ??
            (f.priority === 400
              ? "leaf2 (s2)"
              : f.priority >= 200
                ? "spine1 / leaf2"
                : f.priority === 0
                  ? "table-miss"
                  : "leaf / spine"),
          table_id: f.table,
          priority: f.priority,
          cookie: f.cookie,
          match: formatObj(f.match),
          actions: formatActions(f.actions),
          packet_count: f.packet_count,
          byte_count: f.byte_count,
          duration_s: f.duration_s,
          status,
          note: f.purpose,
        };
      })
      .sort((a, b) => {
        if (b.priority !== a.priority) return b.priority - a.priority;
        if (a.status === b.status) return 0;
        return a.status === "mitigation" ? -1 : 1;
      });

    const roomPue = computeRoomPue(racks);

    // Live 10 Hz current metrics directly from wireState (every 100ms frame)
    const current_metrics: TelemetryPoint = {
      timestamp: new Date().toLocaleTimeString("en-GB", { hour12: false }),
      throughput_gbps: st.fabric.throughput_gbps,
      latency_ms: st.fabric.avg_rtt_ms,
      packet_loss_pct: st.fabric.loss_pct,
      business_udp_goodput_mbps: st.fabric.business_udp_goodput_mbps,
      business_load: st.fabric.business_load,
      business_udp_loss_pct: st.fabric.business_udp_loss_pct,
      h3_egress_cap_mbps: st.fabric.h3_egress_cap_mbps,
      model_upstream_cap_gbps: st.fabric.model_upstream_cap_gbps,
      h3_nominal_cap_mbps: st.fabric.h3_nominal_cap_mbps,
      border_ingress_cap_mbps: st.fabric.border_ingress_cap_mbps,
      border_offered_mbps: st.fabric.border_offered_mbps,
      border_policer_drop_pps: st.fabric.border_policer_drop_pps,
      scrub_rx_mbps: st.fabric.scrub_rx_mbps,
      model_scrub_gbps: st.fabric.model_scrub_gbps,
      active_rules: st.fabric.flows_active,
      pue: roomPue,
    };

    const host3Node = st.nodes.find((n) => n.id === "host3");
    const rackA2 = racks.find((r) => r.id === "Rack-A2");
    const rackB3 = racks.find((r) => r.id === "Rack-B3");

    const thresh = st.policies.thermal_threshold_c ?? 33.8;
    const b3Overheated = (rackB3?.temp_out_c ?? 30.6) >= thresh;
    const a2Overheated = (rackA2?.temp_out_c ?? 31.6) >= thresh;
    const ddosMeterConverged = meterConvergedRef.current;
    const ddosScrubVerified = st.policies.scrub && st.fabric.loss_pct <= 5.0 && !b3Overheated;
    const ddosHybridVerified = Boolean(st.policies.hybrid_guard) && !a2Overheated && !b3Overheated;
    const spineRerouteVerified = st.policies.reroute && st.fabric.loss_pct <= 5.0;

    const isMitigated =
      (active_scenario === "ddos" && (ddosScrubVerified || ddosMeterConverged || ddosHybridVerified)) ||
      (active_scenario === "east_west_scan" && st.policies.isolate) ||
      (active_scenario === "spine_failure" && spineRerouteVerified);

    const elapsedLiveS =
      frozenMttrRef.current !== null
        ? frozenMttrRef.current
        : faultStartMsRef.current !== null
          ? Number(((Date.now() - faultStartMsRef.current) / 1000).toFixed(1))
          : 0;

    let step_stage: LiveComputationStats["step_stage"] = 0;
    if (active_scenario !== "normal") {
      if (isMitigated) step_stage = 4;
      else if (
        st.policies.meter_rate_gbps !== null ||
        st.policies.scrub ||
        st.policies.reroute ||
        (active_scenario === "ddos" && ddosEnteredRegulationRef.current)
      ) {
        step_stage = 3;
      } else if (focusedRack || viewMode !== "physical") step_stage = 2;
      else step_stage = 1;
    }

    const live_calc: LiveComputationStats = {
      tick: st.tick,
      uptime_s: st.uptime_s,
      live_pps: livePps,
      a2_rx_gbps: host3Node?.rx_gbps ?? 0.55,
      a2_power_kw: rackA2?.power_kw ?? 1.22,
      a2_temp_out_c: rackA2?.temp_out_c ?? 32.2,
      b3_temp_out_c: rackB3?.temp_out_c ?? 32.1,
      peak_loss_pct: Number(peakLossRef.current.toFixed(2)),
      peak_latency_ms: Number(peakRttRef.current.toFixed(2)),
      peak_temp_c: Number(peakTempRef.current.toFixed(1)),
      actual_mttr_s: elapsedLiveS,
      step_stage,
    };

    const comparison: ComparisonMetrics = (() => {
      if (active_scenario === "ddos") {
        return {
          scenario_label_zh: "外部 DDoS 流量洪泛 (Edge -> Rack-A2 host3)",
          scenario_label_en: "External DDoS Flood (Edge -> Rack-A2 host3)",
          traditional_mttr_s: 900,
          sdn_mttr_s: elapsedLiveS > 0 ? elapsedLiveS : 4.2,
          traditional_loss_pct: peakLossRef.current > 1 ? peakLossRef.current : st.fabric.loss_pct,
          sdn_loss_pct: st.fabric.loss_pct,
          traditional_latency_ms: peakRttRef.current > 1 ? peakRttRef.current : st.fabric.avg_rtt_ms,
          sdn_latency_ms: st.fabric.avg_rtt_ms,
          same_rack_impact_pct: 0,
          mitigated: ddosScrubVerified || ddosMeterConverged || ddosHybridVerified,
        };
      }
      if (active_scenario === "east_west_scan") {
        return {
          scenario_label_zh: "内网东西向横向扫描 (Rack-A2 18U -> Rack-A3)",
          scenario_label_en: "East-West Lateral Scan (Rack-A2 18U -> Rack-A3)",
          traditional_mttr_s: 1200,
          sdn_mttr_s: elapsedLiveS > 0 ? elapsedLiveS : 1.8,
          traditional_loss_pct: 14.2,
          sdn_loss_pct: st.fabric.loss_pct,
          traditional_latency_ms: peakRttRef.current > 1 ? peakRttRef.current : st.fabric.avg_rtt_ms,
          sdn_latency_ms: st.fabric.avg_rtt_ms,
          same_rack_impact_pct: 0,
          mitigated: st.policies.isolate,
        };
      }
      if (active_scenario === "spine_failure") {
        return {
          scenario_label_zh: "核心 Spine-1 链路断开故障",
          scenario_label_en: "Core Spine-1 Uplink Failure",
          traditional_mttr_s: 45,
          sdn_mttr_s: elapsedLiveS > 0 ? elapsedLiveS : 0.4,
          traditional_loss_pct: peakLossRef.current > 1 ? peakLossRef.current : st.fabric.loss_pct,
          sdn_loss_pct: st.fabric.loss_pct,
          traditional_latency_ms: peakRttRef.current > 1 ? peakRttRef.current : st.fabric.avg_rtt_ms,
          sdn_latency_ms: st.fabric.avg_rtt_ms,
          same_rack_impact_pct: 0,
          mitigated: st.policies.reroute,
        };
      }
      return {
        scenario_label_zh: "正常业务基线 (Leaf-Spine 无阻塞运行)",
        scenario_label_en: "Normal Baseline (Leaf-Spine Non-blocking)",
        traditional_mttr_s: 900,
        sdn_mttr_s: 0,
        traditional_loss_pct: 0,
        sdn_loss_pct: st.fabric.loss_pct,
        traditional_latency_ms: st.fabric.avg_rtt_ms,
        sdn_latency_ms: st.fabric.avg_rtt_ms,
        same_rack_impact_pct: 0,
        mitigated: true,
      };
    })();

    return {
      stage: st.stage,
      b3_airflow_scale: st.b3_airflow_scale ?? null,
      engine_mode: st.engine === "mininet" ? "mininet" : "sim",
      active_scenario,
      view_mode: viewMode,
      focused_rack: focusedRack,
      policies: {
        attack_rate_gbps: st.attack.active ? st.attack.intensity_gbps : attackRateDraft,
        meter_rate_gbps: st.policies.meter_rate_gbps,
        divert_scrubber: st.policies.scrub,
        hybrid_guard: Boolean(st.policies.hybrid_guard),
        micro_segmentation: st.policies.isolate,
        dynamic_reroute: st.policies.reroute,
        auto_pilot: Boolean(st.policies.auto_pilot),
        predictive_mode: st.policies.predictive_mode ?? true,
        online_calibration: st.policies.online_calibration ?? true,
        thermal_threshold_c: st.policies.thermal_threshold_c ?? 33.8,
        auto_decision_reason: st.policies.auto_decision_reason ?? "",
        last_failover_ms: st.policies.last_failover_ms ?? null,
      },
      forecast: st.forecast ?? null,
      calibration: st.calibration ?? null,
      decision_snapshot: st.decision_snapshot ?? null,
      racks,
      links,
      flow_rules,
      telemetry_history: history,
      current_metrics,
      live_calc,
      comparison,
      event_logs: logs,
      lan_pad_url: lanPadUrl,
    };
  }, [attackRateDraft, focusedRack, history, lanPadUrl, livePps, logs, viewMode, wireFlows, wireState]);

  return {
    snapshot,
    connected,
    sendCommand,
    padJoinedSeq,
    connectedClients: wireState?.fabric.clients ?? 0,
    notifyPadJoined,
  };
}
