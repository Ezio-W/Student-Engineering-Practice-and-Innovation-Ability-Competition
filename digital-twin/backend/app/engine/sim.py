"""Pure-Python simulator: the Day-1 engine and the on-stage fallback (备引擎).

Same wire protocol as the Mininet engine, so the front-end cannot tell them
apart. The model is deliberately small and explainable -- every number we put
on screen has to survive a judge asking "where does this come from?".

Engineering formulas
--------------------
business      : 0.55 Gbps/host + 0.08*sin(0.7t + phase), 万兆接入
attack edge   : flood arrives at leaf port ingress of the victim rack
  no policy   : offered = attack + business                     (全部压到业务端)
  meter rate R: allowed = min(offered, R)，其余在交换机上被 meter 丢弃
  scrubber    : 97 % 的洪泛被牵引至 Rack-B3 清洗，
                offered = business + 0.03 * attack               (清洗残差)
victim loss   : 业务实例服务能力 SVC_CAP = 1.5 Gbps，
                loss = max(0, offered - SVC_CAP) / offered      (尾丢弃)
lateral scan  : 0.06 Gbps probe burst, 48 kpps; isolate => DROP on s2-eth3
link failure  : 4 x 10G leaf->spine1 down; without reroute cross-rack loss 72 %,
                with SDN reroute traffic shifts to spine2 and RTT +2.4 ms (ECMP)
thermal       : First-principles sensible heat transfer + published benchmarks:
                G_th   = rho * c_p * V_dot = 1.18 * 1.005 * 0.124 = 0.1471 kW/K (ASHRAE TC 9.9)
                P_srv  = 0.251 + 0.499 * min(1, G / 2.5)   [kW] (Dell PowerEdge R760 SPECpower)
                P_tor  = 0.375 + 0.225 * min(1, G / 10.0)  [kW] (Cisco Nexus 93180YC-FX3)
                P_B3   = 0.600 + 0.0125 * G_clean + P_tor(G_clean) [kW] (Poseidon / ADS class)
                T_out  = T_in + P_rack / G_th              [C], T_in = 24.0 C
                tau_heat = 0.80 s, tau_cool = 1.25 s (dt-invariant exponential Euler)
                T_sup  = max(15.0, 24.0 - max(0.0, T_out - 32.5))
                COP    = 0.0068*T_sup^2 + 0.0008*T_sup + 0.458 (Moore et al., USENIX ATC 2005)
                PUE    = clip(1.0 + 1.0/COP + 0.05, 1.20, 1.90)
"""
from __future__ import annotations

import math
import random
import time

from .. import topo
from ..protocol import (
    Alert, Attack, DecisionSnapshot, Fabric, Flow, Link, LinkState, Node,
    NodeStatus, Policies, PolicyForecast, Rack, Scan, Scope, Severity,
    StateData, TwinCalibration, TwinForecast,
)
from .base import CommandRejected, NetworkEngine

BASE_HOST_GBPS = 0.55
SVC_CAP_GBPS = 1.5            # 被攻击业务实例的服务能力，超过即尾丢弃
SCRUB_EFFICIENCY = 0.97
HYBRID_COLLATERAL_LOSS_PCT = 4.5 # 上游粗粒度削峰带来的轻微附带丢包 (%)
SCAN_GBPS = 0.06
SPINE_FAIL_LOSS_PCT = 72.0
REROUTE_RTT_PENALTY_MS = 2.4

# First-principles thermodynamic & published hardware benchmark parameters
AIR_RHO_KG_M3 = 1.18          # Air density at 24 C sea level [kg/m^3] (ASHRAE TC 9.9)
AIR_CP_KJ_KG_K = 1.005        # Specific heat capacity of dry air [kJ/(kg*K)]
RACK_AIRFLOW_M3_S = 0.124     # Rack cooling airflow (~263 CFM) [m^3/s]
RACK_G_TH_KW_K = AIR_RHO_KG_M3 * AIR_CP_KJ_KG_K * RACK_AIRFLOW_M3_S  # ~0.1471 kW/K
T_INLET_C = 24.0              # ASHRAE TC 9.9 recommended cold-aisle inlet [C]

P_SRV_IDLE_KW = 0.251         # Dell PowerEdge R760 active idle [kW] (SPECpower_ssj2008)
P_SRV_MAX_KW = 0.750          # Dell PowerEdge R760 100% load [kW] (SPECpower_ssj2008)
SRV_NIC_SAT_GBPS = 2.5        # Host CPU/NIC saturation scale [Gbps]

P_TOR_IDLE_KW = 0.375         # Cisco Nexus 93180YC-FX3 typical [kW] (Datasheet)
P_TOR_MAX_KW = 0.600          # Cisco Nexus 93180YC-FX3 max [kW] (Datasheet)
TOR_CAP_GBPS = 10.0           # Access ToR forwarding saturation scale [Gbps]

P_SCRUB_BASE_KW = 0.600       # 2x redundant scrubbing appliances (2x 300 W) [kW]
K_SCRUB_KW_PER_GBPS = 0.0125  # Scrubber DPI dynamic power [kW/Gbps] (NDSS 2020 Poseidon)

THERMAL_TAU_HEAT_S = 0.80     # 演示时间压缩升温时间常数 (s)
THERMAL_TAU_COOL_S = 1.25     # 演示时间压缩降温时间常数 (s)


def _clip(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


class SimEngine(NetworkEngine):
    name = "sim"

    def __init__(self) -> None:
        self.t0 = time.time()
        self.tick = 0
        self._alerts: list[Alert] = []
        self._active: dict[str, Alert] = {}
        self._flow_state: dict[str, tuple[float, int, int]] = {}
        self._last_flow_tick: int = -1
        self._last_dt: float = 0.1
        self._rng = random.Random(2027)
        self._residual_gbps = 0.0
        self._offered_gbps = 0.0
        self._cleaned_gbps = 0.0
        self._dropped_gbps = 0.0
        self._scan_blocked = False
        self._rack_temp_out: dict[str, float] = {}
        self._plant_airflow_scale: dict[str, float] = {rid: 1.0 for rid in topo.RACK_IDS}
        self._est_g_th: dict[str, float] = {rid: RACK_G_TH_KW_K for rid in topo.RACK_IDS}
        self._twin_ema_sq_err: float = 0.0
        self._twin_param_overrides: dict[str, float] = {}
        self._last_forecast: TwinForecast | None = None
        self._last_decision: DecisionSnapshot | None = None
        self._decision_captured: bool = False
        self._auto_ddos_elapsed = 0.0
        self._auto_meter_cooldown = 0.0
        self._auto_scan_elapsed = 0.0
        self._auto_link_elapsed = 0.0
        self._scan_detect_window_s = 0.0
        self._obs_ingress_gbps = 0.0
        self._obs_drop_pct = 0.0
        self._obs_policer_dropped_gbps = 0.0
        self._obs_host3_kpps = 0.12
        self._obs_host3_dst_fanout = 1
        self._obs_link_los_count = 0
        self.reset()

    # ------------------------------------------------------------------ #
    # lifecycle
    # ------------------------------------------------------------------ #
    def start(self) -> None:
        self.t0 = time.time()

    def stop(self) -> None:
        pass

    def reset(self) -> dict:
        prev_pol = getattr(self, "policies", None)
        keep_auto = prev_pol.auto_pilot if prev_pol else False
        keep_cal = prev_pol.online_calibration if prev_pol else True
        keep_thresh = prev_pol.thermal_threshold_c if prev_pol else 33.8
        self.policies = Policies(
            auto_pilot=keep_auto,
            predictive_mode=prev_pol.predictive_mode if prev_pol else True,
            online_calibration=keep_cal,
            thermal_threshold_c=keep_thresh,
        )
        self.attack = Attack()
        self.scan = Scan()
        self.link_down: set[str] = set()
        self._flow_state.clear()
        self._last_flow_tick = -1
        self._residual_gbps = 0.0
        self._offered_gbps = 0.0
        self._cleaned_gbps = 0.0
        self._dropped_gbps = 0.0
        self._scan_blocked = False
        self._plant_airflow_scale = {rid: 1.0 for rid in topo.RACK_IDS}
        self._est_g_th = {rid: RACK_G_TH_KW_K for rid in topo.RACK_IDS}
        self._twin_ema_sq_err = 0.0
        self._rack_temp_out = self._init_idle_temps()
        self._last_forecast = None
        self._last_decision = None
        self._decision_captured = False
        self._auto_ddos_elapsed = 0.0
        self._auto_meter_cooldown = 0.0
        self._auto_scan_elapsed = 0.0
        self._auto_link_elapsed = 0.0
        self._scan_detect_window_s = 0.0
        self._obs_ingress_gbps = 0.0
        self._obs_drop_pct = 0.0
        self._obs_policer_dropped_gbps = 0.0
        self._obs_host3_kpps = 0.12
        self._obs_host3_dst_fanout = 1
        self._obs_link_los_count = 0
        for aid in list(self._active):
            self._clear_alert(aid)
        self.tick = 0
        self.t0 = time.time()
        return {"reset": True}

    @property
    def uptime_s(self) -> float:
        return time.time() - self.t0

    # ------------------------------------------------------------------ #
    # model
    # ------------------------------------------------------------------ #
    def _business(self, host_id: str, t: float) -> float:
        idx = int(host_id[4:])
        return BASE_HOST_GBPS + 0.08 * math.sin(0.7 * t + idx * 0.9) \
            + self._rng.uniform(-0.012, 0.012)

    def step(self, dt_s: float, *, forecast: bool = True) -> None:
        self.tick += 1
        self._last_dt = dt_s
        t = self.uptime_s

        # --- policy outcome on the victim path -------------------------
        # `offered` = what actually reaches the victim NIC after the policy,
        # `bad`     = the malicious share of it, `cleaned`/`dropped` describe
        #             where the rest went (scrubber vs meter drop).
        atk = self.attack
        bad = 0.0
        cleaned = 0.0
        dropped = 0.0
        offered = 0.0
        if atk.active:
            victim_biz = self._business(atk.target_host or "host3", t)
            demand = atk.intensity_gbps + victim_biz
            if self.policies.scrub:
                cleaned = atk.intensity_gbps * SCRUB_EFFICIENCY
                bad = atk.intensity_gbps - cleaned
                offered = victim_biz + bad
            elif self.policies.hybrid_guard:
                upstream_in = min(atk.intensity_gbps, self._hybrid_upstream_cap_gbps())
                allowed = victim_biz + upstream_in
                dropped = demand - allowed
                offered = allowed
                bad = max(0.0, offered - victim_biz)
            elif self.policies.meter_rate_gbps is not None:
                allowed = min(demand, self.policies.meter_rate_gbps)
                dropped = demand - allowed
                offered = allowed
                bad = max(0.0, offered - victim_biz)
            else:
                offered = demand
                bad = atk.intensity_gbps
        self._residual_gbps = bad
        self._offered_gbps = offered
        self._cleaned_gbps = cleaned
        self._dropped_gbps = dropped

        # --- scan outcome ---------------------------------------------
        scan_blocked = self.scan.active and self.policies.isolate
        self._scan_blocked = scan_blocked

        # --- alerts ----------------------------------------------------
        if atk.active and not self.policies.scrub and self._residual_gbps > 0.5:
            self._raise("DDoS_FLOOD", Severity.critical,
                        f"DDoS 洪泛进入 {atk.target_host}，{atk.intensity_gbps:.1f} Gbps，"
                        f"业务丢包 {self._victim_drop_pct():.1f}%",
                        Scope(rack=atk.target_rack, u=18, node=atk.target_host,
                              port=atk.port))
        else:
            self._clear("DDoS_FLOOD")

        if self.scan.active and not scan_blocked:
            self._raise("LATERAL_SCAN", Severity.warning,
                        f"内网横向扫描：{self.scan.src_host} 高频探测相邻机柜（边界防火墙不可见）",
                        Scope(rack=self.scan.src_rack, u=self.scan.src_u,
                              node=self.scan.src_host, port="s2-eth3"))
        else:
            self._clear("LATERAL_SCAN")

        if self.link_down:
            self._raise("LINK_DOWN", Severity.critical,
                        f"核心链路故障：{len(self.link_down)} 条 leaf->spine1 中断",
                        Scope(link="spine1", node="spine1"))
        else:
            self._clear("LINK_DOWN")

        hot = self._hottest_rack()
        if hot and hot.pue > 1.62:
            self._raise("THERMAL_WARN", Severity.warning,
                        f"{hot.id} 机柜 PUE {hot.pue:.2f}、出风 {hot.temp_out_c:.1f}℃，"
                        f"网络过载正在转化为热负荷",
                        Scope(rack=hot.id))
        else:
            self._clear("THERMAL_WARN")

        self._sample_port_telemetry()
        prev_temps = dict(self._rack_temp_out)
        biz_traffic = self._rack_traffic()
        self._update_thermal_inertia(dt_s, biz_traffic)
        self._update_online_calibration(dt_s, prev_temps, biz_traffic)
        if forecast:
            self._last_forecast = self._compute_twin_forecast()
        if self.policies.auto_pilot:
            self._run_auto_pilot(dt_s)

    def _sample_port_telemetry(self) -> None:
        """Populate observable simulated port/host telemetry counters."""
        self._obs_ingress_gbps = self._offered_gbps
        self._obs_drop_pct = self._victim_drop_pct()
        self._obs_policer_dropped_gbps = self._dropped_gbps
        if self.scan.active:
            self._obs_host3_kpps = 48.0
            self._obs_host3_dst_fanout = len(self.scan.dst_hosts)
        else:
            self._obs_host3_kpps = 0.12 + self._rng.uniform(-0.02, 0.02)
            self._obs_host3_dst_fanout = 1
        self._obs_link_los_count = len(self.link_down)

    @staticmethod
    def _server_power(traffic_gbps: float) -> float:
        return P_SRV_IDLE_KW + (P_SRV_MAX_KW - P_SRV_IDLE_KW) * min(
            1.0, max(0.0, traffic_gbps) / SRV_NIC_SAT_GBPS
        )

    @staticmethod
    def _tor_power(traffic_gbps: float) -> float:
        return P_TOR_IDLE_KW + (P_TOR_MAX_KW - P_TOR_IDLE_KW) * min(
            1.0, max(0.0, traffic_gbps) / TOR_CAP_GBPS
        )

    def _plant_g_th(self, rid: str | None = None) -> float:
        scale = self._plant_airflow_scale.get(rid, 1.0) if rid else 1.0
        return AIR_RHO_KG_M3 * AIR_CP_KJ_KG_K * RACK_AIRFLOW_M3_S * scale

    def _init_idle_temps(self) -> dict[str, float]:
        idle_biz = {rid: BASE_HOST_GBPS * len(info["hosts"]) for rid, info in topo.ACCESS.items()}
        temps: dict[str, float] = {}
        for rid in topo.RACK_IDS:
            _, t_out, _ = self._pue_of(self._rack_power(rid, idle_biz), rid=rid)
            temps[rid] = t_out
        return temps

    def _rack_power(self, rid: str, biz_traffic: dict[str, float]) -> float:
        if rid in topo.ACCESS:
            rack_biz = biz_traffic.get(rid, 0.0)
            peer_biz = rack_biz * 0.5
            if self.attack.active and self.attack.target_rack == rid:
                victim_load = self._offered_gbps
                if self.policies.scrub:
                    atk_tor = self._residual_gbps
                elif self.policies.hybrid_guard:
                    atk_tor = min(self.attack.intensity_gbps, self._hybrid_upstream_cap_gbps())
                else:
                    atk_tor = self.attack.intensity_gbps
                tor_in = rack_biz + atk_tor
            else:
                victim_load = peer_biz
                tor_in = rack_biz
            return self._server_power(victim_load) + self._server_power(peer_biz) + self._tor_power(tor_in)
        if rid == "B3":
            scrub_gb = self._cleaned_gbps if (self.attack.active and self.policies.scrub) else 0.0
            return P_SCRUB_BASE_KW + K_SCRUB_KW_PER_GBPS * scrub_gb + self._tor_power(scrub_gb)
        total_biz = sum(biz_traffic.values())
        if rid in ("B1", "B2"):
            if self.link_down:
                if rid == "B1":
                    spine_gb = 0.0
                else:
                    spine_gb = total_biz if self.policies.reroute else 0.5 * total_biz
            else:
                spine_gb = 0.5 * total_biz
                if rid == "B1" and self.attack.active and self.policies.scrub:
                    spine_gb += self._cleaned_gbps
            return 2.0 * P_TOR_IDLE_KW + (P_TOR_MAX_KW - P_TOR_IDLE_KW) * min(1.0, spine_gb / TOR_CAP_GBPS)
        # B4 (Border gateway)
        border_gb = total_biz * 0.18 + (self.attack.intensity_gbps if self.attack.active else 0.0)
        return 2.0 * P_TOR_IDLE_KW + (P_TOR_MAX_KW - P_TOR_IDLE_KW) * min(1.0, border_gb / TOR_CAP_GBPS)

    def _update_thermal_inertia(self, dt_s: float, biz_traffic: dict[str, float] | None = None) -> None:
        if biz_traffic is None:
            biz_traffic = self._rack_traffic()
        for rid in topo.RACK_IDS:
            power = self._rack_power(rid, biz_traffic)
            _, target_out, _ = self._pue_of(power, rid=rid)
            cur = self._rack_temp_out.get(rid, target_out)
            tau_s = THERMAL_TAU_HEAT_S if target_out > cur else THERMAL_TAU_COOL_S
            alpha = 1.0 - math.exp(-max(0.0, dt_s) / tau_s)
            jitter = self._rng.uniform(-0.008, 0.008) if rid in ("A2", "B3") else 0.0
            self._rack_temp_out[rid] = round(cur + alpha * (target_out - cur) + jitter, 3)

    def _update_online_calibration(
        self,
        dt_s: float,
        prev_temps: dict[str, float],
        biz_traffic: dict[str, float],
    ) -> None:
        """Online recursive thermal conductance (G_th) estimator from live temp/power."""
        if dt_s <= 0.0:
            return
        alpha_h = 1.0 - math.exp(-dt_s / THERMAL_TAU_HEAT_S)
        alpha_c = 1.0 - math.exp(-dt_s / THERMAL_TAU_COOL_S)
        for rid in ("A2", "B3"):
            power = self._rack_power(rid, biz_traffic)
            t_prev = prev_temps.get(rid, T_INLET_C + power / self._est_g_th[rid])
            t_cur = self._rack_temp_out.get(rid, t_prev)
            pred_ss = T_INLET_C + power / max(1e-4, self._est_g_th[rid])
            pred_alpha = alpha_h if pred_ss > t_prev else alpha_c
            pred_t = t_prev + pred_alpha * (pred_ss - t_prev)
            err = t_cur - pred_t
            self._twin_ema_sq_err = 0.85 * self._twin_ema_sq_err + 0.15 * (err * err)

            if self.policies.online_calibration:
                obs_alpha = alpha_h if t_cur >= t_prev else alpha_c
                t_ss_obs = t_prev + (t_cur - t_prev) / max(obs_alpha, 1e-6)
                g_obs = power / max(0.5, t_ss_obs - T_INLET_C)
                g_obs = _clip(g_obs, 0.5 * RACK_G_TH_KW_K, 1.5 * RACK_G_TH_KW_K)
                self._est_g_th[rid] = 0.88 * self._est_g_th[rid] + 0.12 * g_obs

    def _detect_anomalies(self, dt_s: float) -> dict[str, bool]:
        """Lightweight threshold-based telemetry detector on observable port counters."""
        # Use pre-Meter demand: post-policy counters can look healthy precisely
        # because the local rule is already doing its job.
        demand = self._obs_ingress_gbps + self._obs_policer_dropped_gbps
        ddos_detected = demand > SVC_CAP_GBPS or self._obs_drop_pct > 5.0
        if self._obs_host3_kpps >= 20.0 and self._obs_host3_dst_fanout >= 4:
            self._scan_detect_window_s += dt_s
        else:
            self._scan_detect_window_s = 0.0
        scan_detected = self._scan_detect_window_s >= 1.2
        link_los_detected = self._obs_link_los_count > 0
        return {
            "ddos_detected": ddos_detected,
            "scan_detected": scan_detected,
            "link_los_detected": link_los_detected,
        }

    def _initial_meter_rate(self) -> float:
        # Small overloads need a useful rate below offered load, not a 2G
        # floor that lets the entire overload through.
        if self.attack.intensity_gbps + BASE_HOST_GBPS <= 2.0:
            return 1.52
        return round(_clip(max(2.0, self.attack.intensity_gbps * 0.42), 1.6, 5.5), 2)

    def _hybrid_upstream_cap_gbps(self) -> float:
        """Model-scale aggregate budget, separate from per-port VM rates."""
        offered = self.attack.intensity_gbps
        return max(.35, 1.2 / (1 + offered / 45.0))

    def _rollout_policy(self, strategy: str, horizon_s: float = 30.0) -> PolicyForecast:
        """Model-predictive lookahead rollout over `horizon_s` using first-principles physics."""
        dt = 0.1
        steps = max(1, int(round(horizon_s / dt)))
        target_rid = self.attack.target_rack or "A2"
        t_a2_init = self._rack_temp_out.get(target_rid, 31.6)
        t_a2 = t_a2_init
        t_b3_init = self._rack_temp_out.get("B3", 30.6)
        t_b3 = t_b3_init
        sim_t = self.uptime_s

        p_srv_max = self._twin_param_overrides.get("P_SRV_MAX_KW", P_SRV_MAX_KW)
        p_tor_max = self._twin_param_overrides.get("P_TOR_MAX_KW", P_TOR_MAX_KW)
        airflow = self._twin_param_overrides.get("RACK_AIRFLOW_M3_S", RACK_AIRFLOW_M3_S)
        nominal_g_th = AIR_RHO_KG_M3 * AIR_CP_KJ_KG_K * airflow
        if self.policies.online_calibration and not self._twin_param_overrides:
            g_th_a2 = self._est_g_th.get(target_rid, nominal_g_th)
            g_th_b3 = self._est_g_th.get("B3", nominal_g_th)
        else:
            g_th_a2 = nominal_g_th
            g_th_b3 = nominal_g_th

        def srv_p(g: float) -> float:
            return P_SRV_IDLE_KW + (p_srv_max - P_SRV_IDLE_KW) * min(1.0, max(0.0, g) / SRV_NIC_SAT_GBPS)

        def tor_p(g: float) -> float:
            return P_TOR_IDLE_KW + (p_tor_max - P_TOR_IDLE_KW) * min(1.0, max(0.0, g) / TOR_CAP_GBPS)

        sim_rate = (
            self.policies.meter_rate_gbps
            if self.policies.meter_rate_gbps is not None
            else self._initial_meter_rate()
        )
        cooldown = 0.0
        alpha_h = 1.0 - math.exp(-dt / THERMAL_TAU_HEAT_S)
        alpha_c = 1.0 - math.exp(-dt / THERMAL_TAU_COOL_S)
        peak_a2 = t_a2_init
        peak_b3 = t_b3_init
        pred_loss = 0.0
        sample_stride = max(1, steps // 6)
        t_s_trace: list[float] = [0.0]
        a2_trace: list[float] = [round(t_a2_init, 2)]
        b3_trace: list[float] = [round(t_b3_init, 2)]

        for step_idx in range(1, steps + 1):
            sim_t += dt
            victim_biz = BASE_HOST_GBPS + 0.08 * math.sin(0.7 * sim_t + 3 * 0.9)
            peer_biz = BASE_HOST_GBPS + 0.08 * math.sin(0.7 * sim_t + 4 * 0.9)
            rack_biz = victim_biz + peer_biz

            if strategy == "scrub":
                cleaned = self.attack.intensity_gbps * SCRUB_EFFICIENCY
                residual = self.attack.intensity_gbps - cleaned
                offered = victim_biz + residual
                tor_in_a2 = rack_biz + residual
                scrub_gb = cleaned
                pred_loss = _clip(max(0.0, offered - SVC_CAP_GBPS) / max(offered, 1e-6) * 100.0, 0.0, 99.9)
            elif strategy == "hybrid":
                upstream_in = min(self.attack.intensity_gbps, self._hybrid_upstream_cap_gbps())
                offered = victim_biz + upstream_in
                tor_in_a2 = rack_biz + upstream_in
                scrub_gb = 0.0
                tail_drop = _clip(max(0.0, offered - SVC_CAP_GBPS) / max(offered, 1e-6) * 100.0, 0.0, 99.9)
                overflow_ratio = max(0.0, self.attack.intensity_gbps - self._hybrid_upstream_cap_gbps()) / max(
                    self.attack.intensity_gbps, 1.0
                )
                collateral = (2.8 + 2.2 * overflow_ratio) * (victim_biz / BASE_HOST_GBPS)
                pred_loss = _clip(max(tail_drop, collateral), 0.0, 99.9)
            else:
                offered = min(self.attack.intensity_gbps + victim_biz, sim_rate)
                pred_loss = _clip(max(0.0, offered - SVC_CAP_GBPS) / max(offered, 1e-6) * 100.0, 0.0, 99.9)
                cooldown += dt
                if cooldown >= 0.4 - 1e-9:
                    cooldown = 0.0
                    if pred_loss > 3.0 and sim_rate > 1.55:
                        step_down = max(0.15, (sim_rate - 1.50) * 0.35)
                        sim_rate = round(max(1.52, sim_rate - step_down), 2)
                tor_in_a2 = rack_biz + self.attack.intensity_gbps
                scrub_gb = 0.0

            p_a2 = srv_p(offered) + srv_p(peer_biz) + tor_p(tor_in_a2)
            p_b3 = P_SCRUB_BASE_KW + K_SCRUB_KW_PER_GBPS * scrub_gb + tor_p(scrub_gb)
            ss_a2 = T_INLET_C + p_a2 / g_th_a2
            ss_b3 = T_INLET_C + p_b3 / g_th_b3
            t_a2 += (alpha_h if ss_a2 > t_a2 else alpha_c) * (ss_a2 - t_a2)
            t_b3 += (alpha_h if ss_b3 > t_b3 else alpha_c) * (ss_b3 - t_b3)
            if t_a2 > peak_a2:
                peak_a2 = t_a2
            if t_b3 > peak_b3:
                peak_b3 = t_b3
            if step_idx % sample_stride == 0 or (step_idx == steps and t_s_trace[-1] < round(step_idx * dt, 1)):
                t_s_trace.append(round(step_idx * dt, 1))
                a2_trace.append(round(t_a2, 2))
                b3_trace.append(round(t_b3, 2))

        room_pue = self._calc_pue(max(t_a2, t_b3))
        thresh = self.policies.thermal_threshold_c
        breaches = (
            (t_a2 >= thresh)
            or (t_b3 >= thresh)
            or (t_a2_init < thresh and peak_a2 >= thresh)
            or (t_b3_init < thresh and peak_b3 >= thresh)
        )
        return PolicyForecast(
            strategy=strategy,
            pred_loss_pct=round(pred_loss, 2),
            pred_a2_peak_c=round(peak_a2, 2),
            pred_a2_steady_c=round(t_a2, 2),
            pred_b3_steady_c=round(t_b3, 2),
            pred_pue=round(room_pue, 3),
            breaches_redline=breaches,
            t_s=t_s_trace,
            a2_trace_c=a2_trace,
            b3_trace_c=b3_trace,
        )

    def _rollout_standby(self, horizon_s: float = 30.0) -> PolicyForecast:
        """Lightweight 6-step standby lookahead under baseline traffic."""
        n_steps = 6
        dt_step = horizon_s / n_steps
        t_a2 = self._rack_temp_out.get("A2", 31.6)
        t_b3 = self._rack_temp_out.get("B3", 30.6)
        peak_a2 = t_a2
        peak_b3 = t_b3
        nominal_g_th = AIR_RHO_KG_M3 * AIR_CP_KJ_KG_K * RACK_AIRFLOW_M3_S
        if self.policies.online_calibration and not self._twin_param_overrides:
            g_th_a2 = self._est_g_th.get("A2", nominal_g_th)
            g_th_b3 = self._est_g_th.get("B3", nominal_g_th)
        else:
            g_th_a2 = nominal_g_th
            g_th_b3 = nominal_g_th

        p_a2 = (
            2.0 * self._server_power(BASE_HOST_GBPS)
            + self._tor_power(2.0 * BASE_HOST_GBPS)
        )
        p_b3 = P_SCRUB_BASE_KW + self._tor_power(0.0)
        ss_a2 = T_INLET_C + p_a2 / g_th_a2
        ss_b3 = T_INLET_C + p_b3 / g_th_b3
        alpha_h = 1.0 - math.exp(-dt_step / THERMAL_TAU_HEAT_S)
        alpha_c = 1.0 - math.exp(-dt_step / THERMAL_TAU_COOL_S)

        t_s_trace: list[float] = [0.0]
        a2_trace: list[float] = [round(t_a2, 2)]
        b3_trace: list[float] = [round(t_b3, 2)]
        for idx in range(1, n_steps + 1):
            t_a2 += (alpha_h if ss_a2 > t_a2 else alpha_c) * (ss_a2 - t_a2)
            t_b3 += (alpha_h if ss_b3 > t_b3 else alpha_c) * (ss_b3 - t_b3)
            if t_a2 > peak_a2:
                peak_a2 = t_a2
            if t_b3 > peak_b3:
                peak_b3 = t_b3
            t_s_trace.append(round(idx * dt_step, 1))
            a2_trace.append(round(t_a2, 2))
            b3_trace.append(round(t_b3, 2))

        thresh = self.policies.thermal_threshold_c
        return PolicyForecast(
            strategy="standby",
            pred_loss_pct=0.0,
            pred_a2_peak_c=round(peak_a2, 2),
            pred_a2_steady_c=round(t_a2, 2),
            pred_b3_steady_c=round(t_b3, 2),
            pred_pue=round(self._calc_pue(max(t_a2, t_b3)), 3),
            breaches_redline=(t_a2 >= thresh) or (t_b3 >= thresh),
            t_s=t_s_trace,
            a2_trace_c=a2_trace,
            b3_trace_c=b3_trace,
        )

    def _compute_twin_forecast(self, horizon_s: float = 30.0) -> TwinForecast:
        t0 = time.perf_counter()
        if not self.attack.active:
            fc_standby = self._rollout_standby(horizon_s)
            compute_ms = round((time.perf_counter() - t0) * 1000.0, 2)
            return TwinForecast(
                horizon_s=horizon_s,
                compute_ms=compute_ms,
                recommended="standby",
                pingpong_risk=False,
                active_attack=False,
                threshold_c=self.policies.thermal_threshold_c,
                meter=fc_standby,
                scrub=None,
                hybrid=None,
            )
        fc_meter = self._rollout_policy("meter", horizon_s)
        fc_scrub = self._rollout_policy("scrub", horizon_s)
        fc_hybrid = self._rollout_policy("hybrid", horizon_s)
        compute_ms = round((time.perf_counter() - t0) * 1000.0, 2)
        pingpong_risk = fc_meter.breaches_redline and fc_scrub.breaches_redline
        if not fc_meter.breaches_redline:
            rec = "meter"
        elif not fc_scrub.breaches_redline:
            rec = "scrub"
        else:
            rec = "hybrid"
        return TwinForecast(
            horizon_s=horizon_s,
            compute_ms=compute_ms,
            recommended=rec,
            pingpong_risk=pingpong_risk,
            active_attack=True,
            threshold_c=self.policies.thermal_threshold_c,
            meter=fc_meter,
            scrub=fc_scrub,
            hybrid=fc_hybrid,
        )

    def _capture_decision(self, fc: TwinForecast | None, recommended: str, t_a2: float) -> None:
        """Freeze the lookahead decision for the demo decision card (first call wins)."""
        if self._decision_captured:
            return
        self._decision_captured = True

        def _trim(pf: PolicyForecast | None) -> PolicyForecast | None:
            if pf is None:
                return None
            return PolicyForecast(
                strategy=pf.strategy,
                pred_loss_pct=pf.pred_loss_pct,
                pred_a2_peak_c=pf.pred_a2_peak_c,
                pred_a2_steady_c=pf.pred_a2_steady_c,
                pred_b3_steady_c=pf.pred_b3_steady_c,
                pred_pue=pf.pred_pue,
                breaches_redline=pf.breaches_redline,
            )

        self._last_decision = DecisionSnapshot(
            ts=round(self.uptime_s, 1),
            attack_gbps=round(self.attack.intensity_gbps, 1),
            target_rack=self.attack.target_rack or "A2",
            a2_temp_c=round(t_a2, 2),
            recommended=recommended,
            compute_ms=round(fc.compute_ms, 3) if fc else 0.0,
            meter=_trim(fc.meter) if fc else None,
            scrub=_trim(fc.scrub) if fc else None,
            hybrid=_trim(fc.hybrid) if fc else None,
        )

    def _activate_hybrid(self, forecast: TwinForecast | None, reason: str) -> None:
        self.policies.hybrid_guard = True
        self.policies.scrub = False
        self.policies.meter_rate_gbps = None
        self.policies.auto_decision_reason = reason
        self._capture_decision(forecast, "hybrid", self._rack_temp_out.get(self.attack.target_rack or "A2", 31.6))

    def _run_auto_pilot(self, dt_s: float) -> None:
        detected = self._detect_anomalies(dt_s)

        # Continue evaluating B3 after diversion has started.
        fc = self._last_forecast if self.policies.predictive_mode else None
        limit = self.policies.thermal_threshold_c
        b3_temp = self._rack_temp_out.get("B3", 30.6)
        if self.attack.active and self.policies.scrub and (
            b3_temp >= limit or (fc and fc.scrub and fc.scrub.breaches_redline)
        ):
            self._activate_hybrid(fc, f"B3 清洗热裕量不足（当前 {b3_temp:.2f}°C，红线 {limit:.1f}°C）→ 停止牵引，启用协同削峰")
            return

        if detected["ddos_detected"] and not self.policies.scrub and not self.policies.hybrid_guard:
            self._auto_ddos_elapsed += dt_s
            self._auto_meter_cooldown += dt_s
            loss = self._victim_drop_pct()
            t_a2 = self._rack_temp_out.get(self.attack.target_rack or "A2", 31.6)
            t_b3 = self._rack_temp_out.get("B3", 30.6)
            fc = self._last_forecast if self.policies.predictive_mode else None

            # Do not steer into a hot scrubber, even before a forecast is available.
            if t_a2 >= self.policies.thermal_threshold_c:
                b3_hot = (fc and fc.scrub and fc.scrub.breaches_redline) or (t_b3 >= self.policies.thermal_threshold_c - 0.5)
                if b3_hot:
                    self._activate_hybrid(fc, "A2 已越温度红线，B3 散热裕量不足 → 启用协同削峰")
                    return
                self.policies.scrub = True
                self.policies.hybrid_guard = False
                self.policies.meter_rate_gbps = None
                self.policies.auto_decision_reason = (
                    f"[热保护联锁] A2 模型温度 {t_a2:.2f}°C ≥ 红线 → 牵引至 B3"
                )
                self._capture_decision(fc, "scrub", t_a2)
                return

            if fc is not None and fc.meter and fc.scrub:
                if self._auto_ddos_elapsed >= 0.4:
                    if fc.recommended == "hybrid":
                        self.policies.hybrid_guard = True
                        self.policies.scrub = False
                        self.policies.meter_rate_gbps = None
                        b3_pred = fc.scrub.pred_b3_steady_c
                        hyb_a2 = fc.hybrid.pred_a2_steady_c if fc.hybrid else t_a2
                        self.policies.auto_decision_reason = (
                            f"[防热乒乓协同降载] 预演发现牵引至 B3 将越线 ({b3_pred:.1f}°C ≥ {self.policies.thermal_threshold_c:.1f}°C) "
                            f"-> 拒绝盲目迁移，启用核心层 prio=320 上游削峰 (A2 预测 {hyb_a2:.1f}°C)"
                        )
                        self._capture_decision(fc, "hybrid", t_a2)
                        return
                    if fc.recommended == "scrub":
                        self.policies.scrub = True
                        self.policies.hybrid_guard = False
                        self.policies.meter_rate_gbps = None
                        self.policies.auto_decision_reason = (
                            f"[孪生前瞻零越限触发] 当前 A2 仅 {t_a2:.1f}°C，30s 预演预测 Meter 将越线至 "
                            f"{fc.meter.pred_a2_steady_c:.1f}°C ({fc.compute_ms:.2f}ms) -> 提前牵引至 Rack-B3 "
                            f"(预测 {fc.scrub.pred_b3_steady_c:.1f}°C)"
                        )
                        self._capture_decision(fc, "scrub", t_a2)
                        return
                    if self._auto_meter_cooldown >= 0.4:
                        self._auto_meter_cooldown = 0.0
                        if self.policies.meter_rate_gbps is None:
                            self.policies.meter_rate_gbps = self._initial_meter_rate()
                        elif loss > 3.0 and self.policies.meter_rate_gbps > 1.55:
                            step_down = max(0.15, (self.policies.meter_rate_gbps - 1.50) * 0.35)
                            self.policies.meter_rate_gbps = round(
                                max(1.52, self.policies.meter_rate_gbps - step_down), 2
                            )
                        self.policies.auto_decision_reason = (
                            f"[孪生前瞻推演 · 保持限流] 30s 预演 Meter 稳态 {fc.meter.pred_a2_steady_c:.1f}°C < "
                            f"{self.policies.thermal_threshold_c:.1f}°C ({fc.compute_ms:.2f}ms) -> "
                            f"收敛至 {self.policies.meter_rate_gbps:.2f}G (省清洗 100%)"
                        )
                        self._capture_decision(fc, "meter", t_a2)
            else:
                if self._auto_ddos_elapsed >= 0.4 and self._auto_meter_cooldown >= 0.4:
                    self._auto_meter_cooldown = 0.0
                    if self.policies.meter_rate_gbps is None:
                        self.policies.meter_rate_gbps = self._initial_meter_rate()
                    elif loss > 3.0 and self.policies.meter_rate_gbps > 1.55:
                        # Closed-loop proportional convergence toward SVC_CAP_GBPS (1.5G)
                        step_down = max(0.15, (self.policies.meter_rate_gbps - 1.50) * 0.35)
                        self.policies.meter_rate_gbps = round(
                            max(1.52, self.policies.meter_rate_gbps - step_down), 2
                        )
                    self.policies.auto_decision_reason = (
                        f"[动态自适应限流] 实时丢包 {loss:.1f}% · Rack-A2 {t_a2:.1f}°C -> "
                        f"自动收敛 OpenFlow Meter 至 {self.policies.meter_rate_gbps:.2f} Gbps"
                    )
                    self._capture_decision(fc, "meter", t_a2)
        else:
            self._auto_ddos_elapsed = 0.0
            self._auto_meter_cooldown = 0.0

        # 2) East-West Scan closed-loop micro-segmentation
        if detected["scan_detected"] and not self.policies.isolate:
            self.policies.isolate = True
            self._auto_scan_elapsed = self._scan_detect_window_s
            self.policies.auto_decision_reason = (
                "[自动安全闭环] 检测到 host3 (Rack-A2 18U) 48 kpps 横向扫描 "
                "-> 自动下发 s2-eth3 DROP 微隔离 (host4 零误伤)"
            )
        else:
            self._auto_scan_elapsed = 0.0

        # 3) Spine-1 Failure millisecond OFPGT_FF fast failover
        if detected["link_los_detected"] and not self.policies.reroute:
            t_b2 = self._rack_temp_out.get("B2", 32.2)
            ms = self._calc_failover_ms()
            self.policies.reroute = True
            self.policies.last_failover_ms = ms
            self.policies.auto_decision_reason = (
                f"[OpenFlow OFPGT_FF 毫秒级快切] 检测到 Spine-1 物理 LOS 中断，"
                f"本地倒换至低温 Spine-2 (Rack-B2, {t_b2:.1f}°C) · 切换耗时 {ms:.1f} ms"
            )
            self._auto_link_elapsed = 0.0
        else:
            self._auto_link_elapsed = 0.0

    def _victim_drop_pct(self) -> float:
        """Tail-drop at the victim's service rate.

        The business VM/app can serve SVC_CAP_GBPS; anything the policy still
        lets through above that is what the judge sees as 丢包率.
        """
        if not self.attack.active:
            return 0.0
        offered = max(self._offered_gbps, 1e-6)
        excess = max(0.0, offered - SVC_CAP_GBPS)
        tail = _clip(excess / offered * 100.0, 0.0, 99.9)
        if self.policies.hybrid_guard:
            overflow_ratio = max(0.0, self.attack.intensity_gbps - self._hybrid_upstream_cap_gbps()) / max(
                self.attack.intensity_gbps, 1.0
            )
            biz_load = self._business("host3", self.uptime_s)
            collateral = (2.8 + 2.2 * overflow_ratio) * (biz_load / BASE_HOST_GBPS) + self._rng.uniform(-0.18, 0.18)
            return _clip(max(tail, collateral), 0.0, 99.9)
        return tail

    # ------------------------------------------------------------------ #
    # snapshot
    # ------------------------------------------------------------------ #
    def _rack_traffic(self) -> dict[str, float]:
        """Pure business traffic per access rack (excluding DDoS residual)."""
        t = self.uptime_s
        acc = {rid: 0.0 for rid in topo.RACK_IDS}
        for rack, info in topo.ACCESS.items():
            for h in info["hosts"]:
                acc[rack] += self._business(h, t)
        return acc

    def _hottest_rack(self) -> Rack | None:
        racks = self._racks_block()
        return max(racks, key=lambda r: r.pue) if racks else None

    def _calc_failover_ms(self) -> float:
        """Real-time BFD + OFPGT_FF failover latency from live fabric RTT."""
        t = self.uptime_s
        all_hosts = [h for info in topo.ACCESS.values() for h in info["hosts"]]
        biz_total = sum(self._business(h, t) for h in all_hosts)
        live_rtt = 1.25 + 0.2 * (biz_total / 8.0)
        return round(30.0 + 1.5 + 2.0 * live_rtt + self._rng.uniform(0.4, 2.6), 1)

    @staticmethod
    def _calc_pue(t_out: float) -> float:
        # Moore et al. (USENIX ATC 2005, HP Labs Utility Data Center) CRAC COP curve
        t_sup = max(15.0, T_INLET_C - max(0.0, t_out - 32.5))
        cop = 0.0068 * (t_sup ** 2) + 0.0008 * t_sup + 0.458
        return _clip(1.0 + 1.0 / cop + 0.05, 1.20, 1.90)

    def _pue_of(self, power_kw: float, rid: str | None = None) -> tuple[float, float, float]:
        # First Law of Thermodynamics sensible heat transfer: dT = P / (rho * c_p * V_dot)
        g_th = self._plant_g_th(rid)
        t_in = T_INLET_C
        t_out = t_in + power_kw / g_th
        pue = self._calc_pue(t_out)
        return round(t_in, 1), round(t_out, 2), round(pue, 2)

    def _racks_block(self) -> list[Rack]:
        biz_traffic = self._rack_traffic()
        out = []
        for rid in topo.RACK_IDS:
            power = self._rack_power(rid, biz_traffic)
            t_in, steady_out, _ = self._pue_of(power, rid=rid)
            t_out = round(self._rack_temp_out.get(rid, steady_out), 2)
            pue = round(self._calc_pue(t_out), 3)
            if rid in topo.ACCESS:
                host_list = topo.ACCESS[rid]["hosts"]
                out.append(Rack(id=rid, role="access", leaf=topo.ACCESS[rid]["leaf"],
                                hosts=host_list, power_kw=round(power, 2),
                                temp_in_c=t_in, temp_out_c=t_out, pue=pue))
            else:
                role = {"B1": "spine", "B2": "spine", "B3": "scrubber",
                        "B4": "border"}[rid]
                out.append(Rack(id=rid, role=role, leaf=None, hosts=[],
                                power_kw=round(power, 2), temp_in_c=t_in,
                                temp_out_c=t_out, pue=pue))
        return out

    def snapshot(self) -> StateData:
        t = self.uptime_s
        nodes: list[Node] = []
        host_rx: dict[str, float] = {}
        for nid, (rack, u) in topo.U_MAP.items():
            kind = topo.NODE_KIND[nid]
            node = Node(id=nid, kind=kind, rack=rack, u=u, ip=topo.NODE_IP[nid],
                        port=topo.HOST_PORT[nid][1] if nid in topo.HOST_PORT else None)
            if kind == "host":
                rx = self._business(nid, t)
                drop = 0.0
                rtt = 1.2 + 0.05 * self._rng.random()
                if self.attack.active and nid == self.attack.target_host:
                    rx = self._offered_gbps
                    drop = self._victim_drop_pct()
                    rtt += self._residual_gbps * 0.9
                if self.scan.active and nid == self.scan.src_host:
                    rx += SCAN_GBPS
                    rtt += 0.4
                node.rx_gbps = round(rx, 2)
                node.tx_gbps = round(rx * 0.72, 2)
                node.drop_pct = round(drop, 2)
                node.rtt_ms = round(rtt, 2)
                host_rx[nid] = rx
                if self.attack.active and nid == self.attack.target_host:
                    node.status = (NodeStatus.isolated if self.policies.scrub
                                   else NodeStatus.attacked)
                elif self.scan.active and nid == self.scan.src_host and self.policies.isolate:
                    node.status = NodeStatus.isolated
                elif drop > 1:
                    node.status = NodeStatus.congested
            elif kind in ("spine", "scrubber", "border"):
                if nid in ("spine1", "spine2"):
                    down = f"leaf1-{nid}" in self.link_down
                    total = sum(host_rx.values()) / len(host_rx) * 4
                    if self.policies.scrub and nid == "spine1" and self.attack.active:
                        total += self._cleaned_gbps
                    node.status = NodeStatus.down if down else NodeStatus.normal
                    node.rx_gbps = round(0.0 if down else total * 0.5, 2)
                elif nid == "scrubber":
                    load = self._cleaned_gbps if self.attack.active else 0.0
                    node.rx_gbps = round(load, 2)
                    node.status = NodeStatus.normal if load else NodeStatus.normal
                else:
                    node.rx_gbps = round(sum(host_rx.values()) * 0.18, 2)
                node.rtt_ms = 0.4
            else:  # leaf
                agg = sum(host_rx[h] for h in topo.ACCESS[rack]["hosts"])
                node.rx_gbps = round(agg, 2)
                node.tx_gbps = round(agg * 0.95, 2)
                node.rtt_ms = 0.6
                node.drop_pct = round(self._victim_drop_pct() if (
                    self.attack.active and rack == self.attack.target_rack) else 0.0, 2)
                if self.attack.active and rack == self.attack.target_rack:
                    node.status = NodeStatus.attacked
                elif self.policies.isolate and rack == "A2":
                    node.status = NodeStatus.isolated
            nodes.append(node)

        links: list[Link] = []
        fabric_gbps = 0.0
        for lid, a, b, kind in topo.LINKS:
            cap = topo.LINK_CAPACITY_GBPS
            util = 0.0
            state = LinkState.up
            note = ""
            if lid in self.link_down:
                links.append(Link(id=lid, a=a, b=b, capacity_gbps=cap, util_pct=0.0,
                                  state=LinkState.down, note="link down (Spine-1 故障)"))
                continue
            if kind == "access":
                host = a
                util = host_rx.get(host, 0.0) / cap * 100.0
            elif kind == "fabric":
                leaf = a
                rack = next(r for r, i in topo.ACCESS.items() if i["leaf"] == leaf)
                leaf_gb = sum(host_rx[h] for h in topo.ACCESS[rack]["hosts"])
                util = leaf_gb / len(topo.SPINES) / cap * 100.0
                if b == "spine2" and self.policies.reroute and self.link_down:
                    util = util * 2.0 if util else 0.0
                    note = "ECMP 重路由承载"
            elif kind == "north":
                util = sum(host_rx.values()) * 0.12 / cap * 100.0
            elif kind == "scrub":
                if self.attack.active and self.policies.scrub and b == "scrubber":
                    util = self._cleaned_gbps / cap * 100.0
                    state = LinkState.cleaning
                    note = "DDoS 流量牵引至 Rack-B3 清洗"
                elif self.attack.active and not self.policies.scrub and a == "spine1":
                    util = self._residual_gbps / cap * 100.0
            if state != LinkState.cleaning:
                if util >= 85:
                    state = LinkState.congested
                elif util >= 60:
                    state = LinkState.high
                else:
                    state = LinkState.up
            fabric_gbps += util / 100.0 * cap
            links.append(Link(id=lid, a=a, b=b, capacity_gbps=cap,
                              util_pct=round(_clip(util, 0, 100), 1),
                              state=state, note=note))

        biz_total = sum(host_rx.values())
        loss = self._victim_drop_pct() if self.attack.active else 0.0
        if self.link_down and not self.policies.reroute:
            loss = max(loss, SPINE_FAIL_LOSS_PCT * 0.35)
        rtt = 1.25 + 0.2 * (biz_total / 8.0)
        if self.attack.active:
            rtt += self._residual_gbps * 0.55
        if self.link_down:
            rtt += 0.6 if self.policies.reroute else 4.8
        fabric = Fabric(
            throughput_gbps=round(biz_total, 2),
            avg_rtt_ms=round(rtt, 2),
            loss_pct=round(_clip(loss, 0, 99.9), 2),
            model_scrub_gbps=self._cleaned_gbps if self.policies.scrub else None,
            model_upstream_cap_gbps=self._hybrid_upstream_cap_gbps() if self.attack.active and self.policies.hybrid_guard else None,
            flows_active=len(self.flows()),
            links_down=len(self.link_down),
            clients=0,
        )
        a2_est = self._est_g_th.get("A2", RACK_G_TH_KW_K)
        b3_est = self._est_g_th.get("B3", RACK_G_TH_KW_K)
        cal = TwinCalibration(
            enabled=self.policies.online_calibration,
            a2_g_th_est=round(a2_est, 4),
            b3_g_th_est=round(b3_est, 4),
            a2_drift_pct=round((a2_est / RACK_G_TH_KW_K - 1.0) * 100.0, 1),
            b3_drift_pct=round((b3_est / RACK_G_TH_KW_K - 1.0) * 100.0, 1),
            rmse_c=round(math.sqrt(max(0.0, self._twin_ema_sq_err)), 3),
        )
        return StateData(
            engine=self.name, tick=self.tick, uptime_s=round(t, 1),
            b3_airflow_scale=self._plant_airflow_scale["B3"],
            fabric=fabric, policies=self.policies.model_copy(),
            attack=self.attack.model_copy(), scan=self.scan.model_copy(),
            racks=self._racks_block(), nodes=nodes, links=links,
            alerts=[a.model_copy() for a in self._active.values()],
            forecast=self._last_forecast.model_copy() if self._last_forecast else None,
            calibration=cal,
            decision_snapshot=self._last_decision.model_copy() if self._last_decision else None,
        )

    # ------------------------------------------------------------------ #
    # OpenFlow table
    # ------------------------------------------------------------------ #
    def flows(self) -> list[Flow]:
        entries: list[dict] = [
            {
                "id": "base-leaf2-h3", "table": 0, "priority": 20, "cookie": "0x10",
                "match": {"switch": "leaf2", "eth_type": "0x0800", "ipv4_dst": "10.0.2.3"},
                "actions": [{"output": "s2-eth3 (host3)"}],
                "purpose": "基础业务转发：leaf2 → host3 (18U)",
            },
            {
                "id": "base-leaf2-h4", "table": 0, "priority": 20, "cookie": "0x10",
                "match": {"switch": "leaf2", "eth_type": "0x0800", "ipv4_dst": "10.0.2.4"},
                "actions": [{"output": "s2-eth4 (host4)"}],
                "purpose": "基础业务转发：leaf2 → host4 (30U 对照机)",
            },
            {
                "id": "base-leaf-local", "table": 0, "priority": 20, "cookie": "0x10",
                "match": {"switch": "leaf1/3/4", "eth_type": "0x0800", "ipv4_dst": "10.0.{1,3,4}.0/24"},
                "actions": [{"output": "LOCAL_HOST_PORTS"}],
                "purpose": "基础业务转发：其余 3 机柜主机直连 (6 条聚合)",
            },
            {
                "id": "base-spine-fabric", "table": 0, "priority": 10, "cookie": "0x10",
                "match": {"switch": "spine1/2", "eth_type": "0x0800", "ipv4_dst": "10.0.0.0/16"},
                "actions": [{"group": "ECMP(leaf1..leaf4)"}],
                "purpose": "基础骨干转发：Spine ↔ Leaf 子网路由",
            },
            {
                "id": "base-leaf-uplink", "table": 0, "priority": 10, "cookie": "0x10",
                "match": {"switch": "leaf1..4", "eth_type": "0x0800"},
                "actions": [{"output": "spine1 (port 1)"}],
                "purpose": "基础跨机柜转发：Leaf 默认上联 Spine-1",
            },
            {
                "id": "table-miss", "table": 0, "priority": 0, "cookie": "0x0",
                "match": {}, "actions": [{"output": "CONTROLLER"}],
                "purpose": "table-miss / packet-in",
            },
        ]
        atk = self.attack
        if atk.active:
            dst = topo.NODE_IP.get(atk.target_host or "host3")
            if self.policies.hybrid_guard:
                entries.append({
                    "id": "hybrid-guard", "table": 0, "priority": 320, "cookie": "0x3ed",
                    "match": {"switch": "spine1", "eth_type": "0x0800",
                              "ipv4_dst": dst, "in_port": "border"},
                    "actions": [{"meter": f"{self._hybrid_upstream_cap_gbps():.3f} Gbps (防热乒乓上游削峰)"}],
                    "purpose": "防热乒乓协同降载：核心层上游削峰 (暂停向过热 B3 牵引)",
                })
            if self.policies.scrub:
                entries.append({
                    "id": "scrub-steer", "table": 0, "priority": 300, "cookie": "0x3e9",
                    "match": {"eth_type": 0x0800, "ipv4_dst": dst},
                    "actions": [{"set_field": {"tunnel_id": 100}},
                                {"output": "spine1-scrubber"}],
                    "purpose": "DDoS 牵引至 Rack-B3 清洗机柜",
                })
            if self.policies.meter_rate_gbps is not None and not self.policies.scrub:
                entries.append({
                    "id": "meter-rate", "table": 0, "priority": 200, "cookie": "0x3ea",
                    "match": {"in_port": atk.port or "s2-eth3", "eth_type": 0x0800,
                              "ipv4_dst": dst},
                    "actions": [{"meter_id": "meter-1",
                                 "rate_gbps": self.policies.meter_rate_gbps},
                                {"output": "spine1"}],
                    "purpose": "OpenFlow Meter 限速（RFC 7014 / OF1.3）",
                })
        if self.scan.active and self.policies.isolate:
            entries.append({
                "id": "micro-isolate", "table": 0, "priority": 400, "cookie": "0x3eb",
                "match": {"in_port": "s2-eth3", "eth_type": 0x0800, "ip_proto": 6},
                "actions": [{"drop": True}],
                "purpose": f"端口级微隔离：阻断 {self.scan.src_host} 横向探测",
            })
        if self.policies.reroute:
            entries.append({
                "id": "ecmp-reroute", "table": 0, "priority": 15, "cookie": "0x3ec",
                "match": {"eth_type": 0x0800},
                "actions": [{"group": "OFPGT_FF(watch:1->out:2)"}],
                "purpose": "Spine-1 故障 OFPGT_FF 毫秒级 ECMP 快速倒换 -> Spine-2",
            })

        out: list[Flow] = []
        now = self.uptime_s
        should_advance = self.tick != self._last_flow_tick
        all_hosts = [h for info in topo.ACCESS.values() for h in info["hosts"]]
        for e in entries:
            created, pkts, _ = self._flow_state.get(e["id"], (now, 0, 0))
            if e["id"] == "table-miss":
                pps = 120
            elif e["id"] == "base-leaf2-h3":
                if self.scan.active and self.policies.isolate:
                    pps = 0
                else:
                    h3_gb = self._business("host3", now) + (self._residual_gbps if atk.active else 0.0)
                    pps = int(h3_gb * 82000)
            elif e["id"] == "base-leaf2-h4":
                pps = int(self._business("host4", now) * 82000)
            elif e["id"] == "base-leaf-local":
                other_gb = sum(
                    self._business(h, now)
                    for h in all_hosts
                    if h not in ("host3", "host4")
                )
                pps = int(other_gb * 82000)
            elif e["id"] == "base-spine-fabric":
                pps = int(sum(self._business(h, now) for h in all_hosts) * 58000)
            elif e["id"] == "base-leaf-uplink":
                pps = 0 if self.link_down else int(sum(self._business(h, now) for h in all_hosts) * 46000)
            elif e["id"] == "meter-rate":
                pps = int((self._residual_gbps + 0.4) * 82000)
            elif e["id"] == "scrub-steer":
                pps = int(self._cleaned_gbps * 82000)
            elif e["id"] == "hybrid-guard":
                pps = int(min(atk.intensity_gbps, self._hybrid_upstream_cap_gbps()) * 82000)
            elif e["id"] == "micro-isolate":
                pps = 48000 if self.scan.active else 0
            else:
                pps = int(sum(h for h in [BASE_HOST_GBPS] * 8) * 42000)
            if should_advance or e["id"] not in self._flow_state:
                pkts += int(pps * self._last_dt)
            self._flow_state[e["id"]] = (created, pkts, 0)
            out.append(Flow(table=e["table"], priority=e["priority"],
                            cookie=e["cookie"], match=e["match"],
                            actions=e["actions"], packet_count=pkts,
                            byte_count=pkts * 640,
                            duration_s=round(now - created, 1),
                            purpose=e["purpose"]))
        self._last_flow_tick = self.tick
        out.sort(key=lambda f: (f.priority, 1 if f.cookie.startswith("0x3e") else 0), reverse=True)
        live = {e["id"] for e in entries}
        for fid in list(self._flow_state):
            if fid not in live:
                del self._flow_state[fid]
        return out

    # ------------------------------------------------------------------ #
    # commands
    # ------------------------------------------------------------------ #
    def _clear_ddos(self) -> None:
        self.attack = Attack()
        self.policies.scrub = False
        self.policies.hybrid_guard = False
        self.policies.meter_rate_gbps = None
        self._residual_gbps = 0.0
        self._offered_gbps = 0.0
        self._cleaned_gbps = 0.0
        self._dropped_gbps = 0.0
        self._auto_ddos_elapsed = 0.0
        self._auto_meter_cooldown = 0.0
        self._last_decision = None
        self._decision_captured = False
        self._clear_alert("ddos")

    def _clear_scan(self) -> None:
        self.scan = Scan()
        self.policies.isolate = False
        self._scan_blocked = False
        self._auto_scan_elapsed = 0.0
        self._scan_detect_window_s = 0.0
        self._clear_alert("scan")

    def _clear_link_failure(self) -> None:
        self.link_down.clear()
        self.policies.reroute = False
        self.policies.last_failover_ms = None
        self._auto_link_elapsed = 0.0
        self._clear_alert("link")

    def apply_command(self, action: str, params: dict) -> dict:
        if action == "inject_ddos":
            rack = str(params.get("target_rack", "A2"))
            if rack not in topo.ACCESS:
                raise CommandRejected("bad_param", f"未知机柜 {rack}")
            gbps = float(params.get("intensity_gbps", 8.0))
            if not 0.1 <= gbps <= 100:
                raise CommandRejected("bad_param", "攻击强度需在 0.1–100 Gbps")
            self._clear_scan()
            self._clear_link_failure()
            self._last_decision = None
            self._decision_captured = False
            was_active = self.attack.active
            host = topo.ACCESS[rack]["hosts"][0]
            self.attack = Attack(active=True, intensity_gbps=gbps,
                                 target_host=host, target_rack=rack,
                                 port=topo.HOST_PORT[host][1])
            if was_active:
                self._auto_ddos_elapsed = 0.0
                self._auto_meter_cooldown = 0.0
                self.policies.hybrid_guard = False
                if self.policies.scrub or self.policies.auto_pilot:
                    self.policies.scrub = False
                    self.policies.meter_rate_gbps = self.policies.meter_rate_gbps or 2.0
            else:
                self.policies.scrub = False
                self.policies.hybrid_guard = False
            return {"target_host": host, "target_rack": rack,
                    "port": topo.HOST_PORT[host][1],
                    "intensity_gbps": gbps}

        if action == "inject_scan":
            host = str(params.get("src_host", "host3"))
            if host not in topo.NODE_KIND or topo.NODE_KIND[host] != "host":
                raise CommandRejected("bad_param", f"未知主机 {host}")
            self._clear_ddos()
            self._clear_link_failure()
            rack, u = topo.U_MAP[host]
            dsts = [h for h in topo.NODE_IP if h.startswith("host") and h != host]
            self.scan = Scan(active=True, src_host=host, src_rack=rack, src_u=u,
                             dst_hosts=dsts)
            self.policies.isolate = False
            return {"src_host": host, "src_rack": rack, "src_u": u,
                    "dst_hosts": dsts, "pps": 48000}

        if action == "inject_link_failure":
            target = str(params.get("link", "spine1"))
            if target == "spine1":
                self._clear_ddos()
                self._clear_scan()
                self.link_down = set(topo.SPINE1_LINKS)
                if self.policies.auto_pilot:
                    t_b2 = self._rack_temp_out.get("B2", 32.2)
                    ms = self._calc_failover_ms()
                    self.policies.reroute = True
                    self.policies.last_failover_ms = ms
                    self.policies.auto_decision_reason = (
                        f"[OpenFlow OFPGT_FF 毫秒级快切] 检测到 Spine-1 物理 LOS 中断，"
                        f"本地倒换至低温 Spine-2 (Rack-B2, {t_b2:.1f}°C) · 切换耗时 {ms:.1f} ms"
                    )
                else:
                    self.policies.reroute = False
                    self.policies.last_failover_ms = None
                return {"links_down": sorted(self.link_down)}
            lid = str(params.get("link_id", ""))
            if lid not in topo.LINK_KIND:
                raise CommandRejected("bad_param", f"未知链路 {lid}")
            self.link_down = {lid}
            return {"links_down": [lid]}

        if action == "set_meter_rate":
            rate = params.get("rate_gbps", None)
            if rate is None:
                self.policies.meter_rate_gbps = None
                return {"meter_rate_gbps": None}
            rate = float(rate)
            if not 0.1 <= rate <= 10:
                raise CommandRejected("bad_param", "限速阈值需在 0.1–10 Gbps")
            self.policies.meter_rate_gbps = rate
            return {"meter_rate_gbps": rate}

        if action == "mitigate_scrub":
            self.policies.scrub = bool(params.get("enabled", True))
            if self.policies.scrub:
                self.policies.hybrid_guard = False
                self.policies.meter_rate_gbps = None
            return {"scrub": self.policies.scrub,
                    "scrub_rack": "B3", "efficiency": SCRUB_EFFICIENCY}

        if action == "micro_isolate":
            self.policies.isolate = bool(params.get("enabled", True))
            return {"isolate": self.policies.isolate,
                    "match": {"in_port": "s2-eth3", "ip_proto": 6},
                    "action": "DROP"}

        if action == "enable_reroute":
            self.policies.reroute = bool(params.get("enabled", True))
            return {"reroute": self.policies.reroute, "target": "spine2",
                    "rtt_penalty_ms": REROUTE_RTT_PENALTY_MS}

        if action == "set_auto_pilot":
            enabled = bool(params.get("enabled", True))
            self.policies.auto_pilot = enabled
            if "predictive_mode" in params:
                self.policies.predictive_mode = bool(params["predictive_mode"])
            if "online_calibration" in params:
                self.policies.online_calibration = bool(params["online_calibration"])
            if "thermal_threshold_c" in params:
                self.policies.thermal_threshold_c = float(params["thermal_threshold_c"])
            self._auto_ddos_elapsed = 0.0
            self._auto_meter_cooldown = 0.0
            self._auto_scan_elapsed = 0.0
            self._auto_link_elapsed = 0.0
            if not enabled:
                self.policies.auto_decision_reason = ""
            else:
                self.policies.auto_decision_reason = (
                    f"[自动闭环护航已启用 · {'孪生前瞻推演' if self.policies.predictive_mode else '被动热阈值对照'}] 热保护红线 {self.policies.thermal_threshold_c:.1f}°C · 实时监控中"
                )
            return {
                "auto_pilot": self.policies.auto_pilot,
                "predictive_mode": self.policies.predictive_mode,
                "thermal_threshold_c": self.policies.thermal_threshold_c,
            }

        if action == "set_rack_cooling":
            rid = str(params.get("rack", "B3"))
            if rid not in topo.RACK_IDS:
                raise CommandRejected("bad_param", f"未知机柜 {rid}")
            scale = float(params.get("airflow_scale", 1.0))
            if not 0.5 <= scale <= 1.3:
                raise CommandRejected("bad_param", "风量比例需在 0.5–1.3 之间")
            self._plant_airflow_scale[rid] = scale
            return {"rack": rid, "airflow_scale": scale}

        if action == "set_engine":
            name = str(params.get("engine", "sim"))
            if name != "sim":
                raise CommandRejected(
                    "engine_unavailable",
                    "mininet 引擎在 Day 6 接入，本版本仅 sim 可用（协议已预留）")
            return {"engine": "sim"}

        if action == "reset":
            return self.reset()

        raise CommandRejected("unknown_action", f"未知指令 {action}")

    # ------------------------------------------------------------------ #
    # alerts
    # ------------------------------------------------------------------ #
    def _raise(self, code: str, sev: Severity, msg: str, scope: Scope) -> None:
        if code in self._active:
            self._active[code].message = msg
            return
        alert = Alert(id=f"{code}-{len(self._alerts) + 1}", severity=sev,
                      code=code, message=msg, scope=scope)
        self._active[code] = alert
        self._alerts.append(alert)

    def _clear_alert(self, code: str) -> None:
        alert = self._active.pop(code, None)
        if alert:
            cleared = alert.model_copy(update={"cleared": True})
            self._alerts.append(cleared)

    def _clear(self, code: str) -> None:
        self._clear_alert(code)

    def drain_alerts(self) -> list[Alert]:
        out, self._alerts = self._alerts, []
        return out
