import { createContext, useContext, useState, type ReactNode } from "react";

export type Lang = "zh" | "en";

const DICT = {
  // Header & Common
  appTitle: { zh: "数据中心数字孪生与 SDN 运维控制台", en: "DCIM + SDN Digital Twin Console" },
  appSub: {
    zh: "2 Spine + 4 Leaf + 8 Host + 清洗机柜 · 东西向安全与弹性运维",
    en: "Leaf-Spine 8-Rack Fabric · East-West Security & Elastic Ops",
  },
  physicalView: { zh: "物理机房视图", en: "Physical View" },
  xrayView: { zh: "逻辑拓扑透视", en: "Topology X-Ray" },
  thermalView: { zh: "热力能耗视图", en: "Thermal / PUE" },
  thermalLegend: { zh: "出风温热力", en: "Outlet Thermal" },
  thermalCool: { zh: "正常 (≤32.5°C)", en: "Cool (≤32.5°C)" },
  thermalWarm: { zh: "升温 (33.5°C)", en: "Warm (33.5°C)" },
  thermalHot: { zh: "热点 (≥34.2°C)", en: "Hotspot (≥34.2°C)" },
  padViewModeTitle: { zh: "大屏三维视图切换", en: "3D Viewport Mode" },
  simEngine: { zh: "Python 仿真引擎 (10 Hz)", en: "Python Sim Engine (10 Hz)" },
  mininetEngine: { zh: "Mininet + OpenFlow 1.3", en: "Mininet + OpenFlow 1.3" },
  ipadViewBtn: { zh: "iPad 控制端", en: "iPad Pad View" },
  screenViewBtn: { zh: "3D 大屏", en: "3D Screen" },
  live: { zh: "实时同步", en: "LIVE" },
  reconnecting: { zh: "重连中", en: "RECONNECT" },
  connecting: { zh: "正在连接数据中心数字孪生网关...", en: "Connecting to DCIM + SDN Digital Twin Gateway..." },

  // Scenario bar
  scenarioLabel: { zh: "工况：", en: "Scenario:" },
  scNormal: { zh: "正常", en: "Baseline" },
  scDdos: { zh: "DDoS", en: "DDoS" },
  scScan: { zh: "横向扫描", en: "Scan" },
  scSpine: { zh: "Spine 断链", en: "Spine Down" },
  resetBtn: { zh: "复位基线", en: "Reset" },
  ipadLanLabel: { zh: "iPad 局域网地址：", en: "iPad LAN URL:" },
  tabTelemetry: { zh: "实时遥测", en: "Telemetry" },
  tabInspector: { zh: "机柜与流表", en: "Rack & Flows" },

  // 3D Viewport
  legendTitle: { zh: "链路利用率与流量状态色阶", en: "Link Utilization & Flow Overlay" },
  legNormal: { zh: "正常业务", en: "Normal" },
  legAttack: { zh: "DDoS / 横向扫描", en: "DDoS / Scan" },
  legDiverted: { zh: "清洗牵引 (Rack-B3)", en: "Diverted (Scrubber)" },
  legDown: { zh: "链路断开", en: "Link Down" },
  resetCamera: { zh: "重置视角", en: "Reset Camera" },

  // Rack badges
  badgeDdos: { zh: "DDoS 告警", en: "DDoS Alert" },
  badgeScan: { zh: "横向扫描", en: "Port Scan" },
  badgeScanTarget: { zh: "扫描目标", en: "Scan Target" },
  badgeIsolated: { zh: "s2-eth3 已隔离", en: "s2-eth3 Isolated" },
  badgeProtected: { zh: "已清洗保护", en: "Protected" },
  badgeScrubbing: { zh: "清洗牵引中", en: "Scrubbing" },
  badgeThermalPingPong: { zh: "热乒乓过温!", en: "Thermal Ping-Pong!" },
  badgeHybridProtected: { zh: "prio=320 协同保护", en: "prio=320 Guarded" },
  badgeScrubber: { zh: "安全清洗机柜", en: "Scrubber" },
  badgeEdge: { zh: "边界网关", en: "Edge Gateway" },
  badgeSpine1: { zh: "Spine-1 核心", en: "Spine-1" },
  badgeSpine2: { zh: "Spine-2 核心", en: "Spine-2" },
  badgeLinkDown: { zh: "链路断开", en: "Link Down" },
  badgeFailover: { zh: "重路由承载", en: "Failover Active" },

  // Telemetry Sidebar
  telemetryHeader: { zh: "全网实时遥测与 SDN 指标", en: "Telemetry & SDN Metrics" },
  chartThroughput: { zh: "全网总吞吐 (Gbps)", en: "Throughput (Gbps)" },
  chartThroughputSub: { zh: "Leaf-Spine 无阻塞架构", en: "Leaf-Spine Fabric" },
  chartLatency: { zh: "跨机柜往返时延 (RTT)", en: "Cross-Rack RTT (ms)" },
  chartLatencySub: { zh: "h1 → h3 端到端往返耗时", en: "h1 → h3 Round-Trip" },
  chartLoss: { zh: "业务丢包率 (%)", en: "Packet Loss (%)" },
  chartLossAnomaly: { zh: "检测到异常丢包", en: "Anomaly Detected" },
  chartLossHealthy: { zh: "运行正常", en: "Healthy" },
  chartRules: { zh: "活跃 OpenFlow 流表项", en: "Active OpenFlow Rules" },
  chartRulesSub: { zh: "OpenFlow 1.3", en: "OpenFlow 1.3" },

  // Rack Inspector
  inspectSuffix: { zh: "物理检视", en: "Inspection" },
  metricsBack: { zh: "返回遥测", en: "Metrics" },
  elevationTitle: { zh: "机柜设备分布 (42U 标准柜)", en: "Rack Layout (42U)" },
  dcimMapping: { zh: "DCIM 物理资产映射", en: "DCIM Physical Mapping" },
  powerLabel: { zh: "功耗", en: "Power" },
  tempLabel: { zh: "进/出风温", en: "In/Out Temp" },
  flowTableTitle: { zh: "OpenFlow 1.3 实时流表", en: "OpenFlow 1.3 Flow Table" },
  liveRulesCount: { zh: "当前流表数", en: "Live Rules" },
  flowTierPolicy: { zh: "策略调控", en: "POLICY" },
  flowTierBase: { zh: "基础转发", en: "BASE FWD" },
  flowTierMiss: { zh: "TABLE-MISS", en: "TABLE-MISS" },
  flowBreakdownPolicy: { zh: "策略", en: "Policy" },
  flowBreakdownBase: { zh: "基础", en: "Base" },
  pktsUnit: { zh: "包", en: "pkts" },

  // iPad Controller
  padHeader: { zh: "SDN 数字孪生 // 现场巡检与评委控制台", en: "SDN DIGITAL TWIN // FIELD INSPECTION" },
  padConnected: { zh: "已连接", en: "ACTIVE" },
  padOffline: { zh: "离线", en: "OFFLINE" },
  padCol1Title: { zh: "① 故障与攻击注入", en: "Fault Injection" },
  padCol2Title: { zh: "② SDN 运维策略调控", en: "SDN Policy Control" },
  padCol3Title: { zh: "③ 传统运维 vs SDN 成效对比", en: "Effectiveness Comparison" },
  padDdosTitle: { zh: "注入 DDoS 流量洪泛 (P0)", en: "DDoS Flood (P0)" },
  padDdosDesc: { zh: "外部洪泛冲击边界网关 -> Rack-A2 (host3)", en: "External volumetric flood: Edge -> Rack-A2" },
  padScanTitle: { zh: "模拟内网横向扫描 (P0)", en: "East-West Port Scan (P0)" },
  padScanDesc: { zh: "失陷主机 Rack-A2 (18U) 向相邻机柜探测", en: "Lateral probe from Rack-A2 (18U) -> Rack-A3" },
  padSpineTitle: { zh: "切断 Spine-1 核心链路 (P1)", en: "Spine Link Failure (P1)" },
  padSpineDesc: { zh: "Spine-1 (Rack-B1) 四条上联光路全部断开", en: "Core uplink loss on Spine-1 (Rack-B1)" },
  padActiveTag: { zh: "触发中", en: "ACTIVE" },
  padAttackSlider: { zh: "DDoS 攻击强度 (Gbps)", en: "Attack Rate (Gbps)" },
  padMeterSlider: { zh: "OpenFlow Meter 限速阈值 (Gbps)", en: "OpenFlow Meter Limit (Gbps)" },
  padApplyMeter: { zh: "下发限速流表", en: "Apply Meter" },
  padClearMeter: { zh: "取消限速", en: "Clear Meter" },
  padScrubberLabel: { zh: "一键牵引至清洗机柜 (Rack-B3)", en: "Divert to Scrubber (Rack-B3)" },
  padScrubberSub: { zh: "下发高优先级流表将 97% 洪泛引流至清洗节点", en: "Redirect 97% DDoS ingress via OpenFlow prio=300" },
  padMicroLabel: { zh: "端口级一键微隔离 (s2-eth3)", en: "Port Micro-Segmentation" },
  padMicroSub: { zh: "精准 DROP 10.0.2.3，同机柜 host4 业务 0% 影响", en: "Isolate s2-eth3 (10.0.2.3) · 0% impact on h4" },
  padRerouteLabel: { zh: "启用 SDN 动态重路由 (Spine-2)", en: "Dynamic Reroute (Spine-2)" },
  padRerouteSub: { zh: "通过 ECMP 将故障流量平滑迁移至 Spine-2", en: "Migrate failed Spine-1 traffic to Spine-2" },
  padXrayLabel: { zh: "切换逻辑拓扑透视 (X-Ray)", en: "Switch Topology X-Ray" },
  padXraySub: { zh: "大屏同步切换 CAD 线框透视与 42U 机柜检视", en: "Toggle CAD wireframe & 42U rack inspection" },
  padFocusBtn: { zh: "大屏聚焦故障机柜 (Rack-A2 详情)", en: "Focus Target Rack (Rack-A2)" },
  padCompSubtitle: { zh: "传统人工/独立网管 vs 本数字孪生闭环", en: "Traditional Ops vs SDN Digital Twin" },
  padMttr: { zh: "MTTR (定位与处置耗时)", en: "MTTR (Locate & Mitigate)" },
  padLoss: { zh: "核心业务丢包率", en: "Packet Loss" },
  padLat: { zh: "端到端平均时延", en: "End-to-End Latency" },
  padSameRack: { zh: "同机柜正常业务受影响", en: "Same-Rack Business Impact" },
  padHealthyNote: { zh: "0% (host4 正常运行)", en: "0% (host4 Healthy)" },
  padTradBar: { zh: "传统运维（命令行 + 独立 DCIM 查表）", en: "Traditional Ops (CLI + Separate DCIM)" },
  padTradRisk: { zh: "定位慢 / 易误断", en: "High Risk" },
  padSdnBar: { zh: "本系统（3D 物理定位 + OpenFlow 下发）", en: "SDN Digital Twin (Unified U-Level Control)" },
  padMitigated: { zh: "已收敛恢复", en: "Mitigated" },
  padMonitoring: { zh: "实时监控中", en: "Monitoring" },

  // Top KPI Strip & Guided Banner
  kpiThroughput: { zh: "全网总吞吐", en: "Fabric Throughput" },
  kpiLatency: { zh: "跨机柜往返时延 (RTT)", en: "Cross-Rack RTT" },
  kpiLatencyMininetTag: { zh: "h1→h3 实测", en: "h1→h3 Live" },
  kpiLatencySimTag: { zh: "h1→h3 往返", en: "h1→h3 E2E" },
  kpiLoss: { zh: "业务丢包率", en: "Packet Loss" },
  kpiLossControlled: { zh: "可控降级 (prio=320)", en: "Controlled (prio=320)" },
  kpiThermal: { zh: "双柜热安全 (A2/B3)", en: "Thermal (A2 / B3)" },
  kpiThermalSafe: { zh: "红线 33.8°C", en: "Redline 33.8°C" },
  kpiThermalBreach: { zh: "超红线!", en: "OVERHEAT!" },
  kpiPue: { zh: "机房能效比 (PUE)", en: "Avg PUE" },
  pueLabel: { zh: "能效比 PUE", en: "PUE" },

  guideNormal: {
    zh: "8 机柜运行正常，点上方「6分钟剧本」或故障按钮开始演示。",
    en: "All 8 racks healthy. Pick a Demo Script or scenario above.",
  },
  guideDdosAttack: {
    zh: "DDoS 告警：Rack-B4 边界大流量冲击 Rack-A2！",
    en: "DDoS Alert: Flood hitting Rack-A2 via Rack-B4!",
  },
  guideDdosMitigated: {
    zh: "无损清洗已生效：97% 洪泛牵引至 Rack-B3，0% 丢包 · 双柜安全。",
    en: "Scrubbing Active: 97% flood diverted to B3, 0% loss.",
  },
  guideDdosMeterMitigated: {
    zh: "Meter 限流已收敛：A2 < 33.8°C 红线，省清洗 100%！",
    en: "Meter Converged: A2 under 33.8°C, 100% scrubber saved!",
  },
  guideDdosHybridMitigated: {
    zh: "防热乒乓生效：prio=320 上游削峰压稳 A2/B3（4.5% 可控降级）。",
    en: "Anti-PingPong Active: prio=320 guard keeps A2/B3 < 33.8°C (4.5% loss).",
  },
  guideDdosThermalPingPong: {
    zh: "🚨 被动温度计热乒乓振荡！A2 ↔ B3 轮流突破 33.8°C，请切回「孪生前瞻 ON」！",
    en: "🚨 Passive Thermal Ping-Pong! A2 <-> B3 oscillating > 33.8°C — switch to Predictive ON!",
  },
  guideDdosThermalBreach: {
    zh: "⚠️ 热越限：Rack-A2 突破 33.8°C 红线，纯限流无法解除热过载！",
    en: "⚠️ Thermal Breach: Rack-A2 > 33.8°C redline!",
  },
  guideScanAttack: {
    zh: "横向渗透告警：Rack-A2 18U (host3) 正在扫描相邻机柜！",
    en: "Scan Alert: host3 (Rack-A2 18U) probing neighbors!",
  },
  guideScanMitigated: {
    zh: "微隔离已生效：DROP s2-eth3 精准阻断 host3，同柜 host4 0% 误伤。",
    en: "Micro-Seg Active: s2-eth3 isolated, host4 0% affected.",
  },
  guideSpineAttack: {
    zh: "Spine-1 断链：核心上联中断，跨机柜严重丢包！",
    en: "Spine-1 Down: Core uplink lost, cross-rack loss!",
  },
  guideSpineMitigated: {
    zh: "毫秒快切已生效：ECMP 平滑切换至 Spine-2 (Rack-B2)。",
    en: "Fast Failover Active: Traffic shifted to Spine-2.",
  },

  actScrubBtn: { zh: "一键牵引至清洗机柜 (Rack-B3)", en: "Divert to Scrubber (Rack-B3)" },
  actMeterBtn: { zh: "下发 2G 限速流表", en: "Apply 2G Meter" },
  actIsolateBtn: { zh: "一键微隔离阻断 (s2-eth3)", en: "Isolate Port (s2-eth3)" },
  actRerouteBtn: { zh: "启用 SDN 动态重路由 (Spine-2)", en: "Enable Reroute (Spine-2)" },

  // 3D Aisle Labels & Device Roles
  aisleFront: { zh: "A 排 · 业务接入", en: "Row A · Access" },
  aisleBack: { zh: "B 排 · 核心与清洗", en: "Row B · Core & Scrub" },
  roleLeaf: { zh: "接入交换机 (ToR Leaf)", en: "ToR Leaf Switch" },
  roleSpine: { zh: "核心汇聚交换机 (Spine)", en: "Core Spine Switch" },
  roleScrubber: { zh: "DDoS 流量清洗中心", en: "DDoS Scrubber Appliance" },
  roleBorder: { zh: "外部边界出口网关", en: "External Border Gateway" },
  roleHostTarget: { zh: "业务主机 (主要受攻/演练靶机)", en: "Compute Host (Demo Target)" },
  roleHostControl: { zh: "正常业务对照机 (验证微隔离零误伤)", en: "Healthy Control Host (Zero-Impact)" },
  roleHostNormal: { zh: "业务计算服务器", en: "Compute Server" },

  // Camera Presets & Dual-Perspective Mode
  camModeOverview: { zh: "全景俯瞰", en: "Overview" },
  camModeFirstPerson: { zh: "第一人称巡检", en: "First-Person" },
  camIso: { zh: "等轴测", en: "Isometric" },
  camTop: { zh: "俯视图", en: "Top-Down" },
  camFront: { zh: "正视图", en: "Front" },
  camHint: { zh: "左键旋转 · 滚轮缩放 · 右键平移 · V 切换视角", en: "Drag orbit · Scroll zoom · Right-drag pan · V toggle" },
  fpWayEntry: { zh: "冷通道入口", en: "Aisle Entry" },
  fpWayAisle: { zh: "冷通道内部", en: "Cold Aisle" },
  fpWayRackA2: { zh: "检视 Rack-A2", en: "Inspect Rack-A2" },
  fpWayCrac: { zh: "精密空调区", en: "CRAC & PDU" },
  fpHint: {
    zh: "WASD / 方向键 / 滚轮缓步漫游 · 鼠标环顾 · 按 M / Esc 切换鼠标显示 · V 切回全景",
    en: "WASD / Arrows / Wheel walk · Mouse look · Press M / Esc toggle cursor · V overview",
  },
  fpCursorLocked: {
    zh: "鼠标已锁定 · 按 M 或 Esc 显示鼠标",
    en: "Cursor Locked · Press M or Esc to Show Cursor",
  },
  fpCursorUnlocked: {
    zh: "鼠标已显示 · 按 M 或点击画面重新锁定视角",
    en: "Cursor Visible · Press M or Click Scene to Lock",
  },
  doorToggleOpen: { zh: "打开网门", en: "Open Door" },
  doorToggleClose: { zh: "关闭网门", en: "Close Door" },

  // Closed-Loop Auto-Pilot
  autoPilotBtn: { zh: "自动闭环", en: "Auto-Pilot" },
  autoPilotSub: {
    zh: "热力学红线 33.8°C + 动态自适应限流，免人工自动处置",
    en: "33.8°C thermal redline + adaptive Meter, zero-touch mitigation",
  },
  autoOnTag: { zh: "开启", en: "ON" },
  autoOffTag: { zh: "手动", en: "MANUAL" },
  autoLockedBadge: { zh: "自动闭环托管中 · 手动策略已锁定", en: "Auto-Pilot Active · Manual Locked" },
  switchManualBtn: { zh: "切手动", en: "Manual" },
  autoManagedTag: { zh: "自动托管", en: "AUTO" },

  // 4-Step Manual Stepper & Live Calculation Readouts
  step1Title: { zh: "① 故障注入", en: "1. Inject Fault" },
  step2Title: { zh: "② 物理与热定位", en: "2. 3D Locate" },
  step3Title: { zh: "③ OpenFlow 调控", en: "3. OpenFlow Policy" },
  step4Title: { zh: "④ 实时成效验证", en: "4. Live Verified" },
  stepIdleHint: { zh: "等待选择上方演练工况", en: "Pick a scenario above" },
  stepLocateBtn: { zh: "查看机柜/热力", en: "Inspect Rack/Heat" },
  liveKernelTitle: { zh: "10 Hz 实时计算内核", en: "10 Hz Live Compute Kernel" },
  tickPrefix: { zh: "步进", en: "Tick" },
  kernelRxCap: { zh: "Rack-A2 入口/上限：", en: "Rack-A2 RX / Cap:" },
  kernelThermal: { zh: "热力学实时求解：", en: "Thermal Solver:" },
  kernelB3Ref: { zh: "清洗柜B3", en: "B3" },
  kernelJointCost: { zh: "网-热联合代价：", en: "Joint Cost (Net+Heat):" },
  whatIfTitle: { zh: "孪生 30s 前瞻预演 (What-If)", en: "Twin 30s Lookahead (What-If)" },
  whatIfMeter: { zh: "仅 Meter 限流：", en: "Meter Only:" },
  whatIfScrub: { zh: "牵引 B3 清洗：", en: "Scrub @ B3:" },
  whatIfHybrid: { zh: "协同削峰 (Hybrid)：", en: "Hybrid Guard:" },
  whatIfBreach: { zh: "越线", en: "Breach" },
  whatIfPingPong: { zh: "热乒乓越线", en: "Ping-Pong" },
  whatIfSafe: { zh: "安全", en: "Safe" },
  whatIfRecScrub: { zh: "推荐: 前瞻牵引 B3", en: "Rec: Preempt Scrub" },
  whatIfRecMeter: { zh: "推荐: 保持 Meter", en: "Rec: Keep Meter" },
  whatIfRecHybrid: { zh: "推荐: 防热乒乓协同降载", en: "Rec: Anti-PingPong Guard" },
  calTitle: { zh: "在线热导自校准：", en: "Twin Calibration:" },
  realElapsedLabel: { zh: "本次实测耗时", en: "Measured MTTR" },
  padRackMatrixTitle: { zh: "8 机柜实时状态与热力速览（点击聚焦大屏）", en: "8-Rack Status & Thermal Matrix (Tap to Focus)" },
  qrBtn: { zh: "扫码控制", en: "Scan QR" },
  qrModalTitle: { zh: "手机 / iPad 扫码直连控制台", en: "Scan to Open Mobile / iPad Console" },
  qrModalHint: {
    zh: "请确保手机或 iPad 与本机连接在同一 Wi-Fi / 手机热点",
    en: "Ensure your phone or iPad is on the same Wi-Fi / hotspot",
  },
  qrClose: { zh: "关闭", en: "Close" },
  demoLabel: { zh: "6分钟剧本：", en: "Demo Script:" },
  demoPreset1: { zh: "① 轻载限流 (3G)", en: "1. Light Meter (3G)" },
  demoPreset2: { zh: "② 重载热迁 (9G)", en: "2. Heavy Thermal (9G)" },
  demoPreset3: { zh: "③ 微隔离 (Scan)", en: "3. Micro-Seg (Scan)" },
  demoPreset4: { zh: "④ 毫秒快切 (Spine)", en: "4. Fast Failover" },
  demoPreset5: { zh: "⑤ 防热乒乓 (B3降额)", en: "5. Anti-PingPong (B3)" },
  demoPresetReset: { zh: "⑥ 复位基线", en: "6. Reset" },

  // Dedicated 30s Lookahead HUD & Pad Panel
  lookaheadHudTitle: { zh: "数字孪生 30s 物理前瞻", en: "30s Twin Lookahead" },
  lookaheadStandby: { zh: "待机巡航", en: "STANDBY" },
  lookaheadActive: { zh: "三策略推演", en: "3-WAY WHAT-IF" },
  lookaheadStandbyHint: {
    zh: "点剧本 ①/②/⑤ 触发三策略对比",
    en: "Run Demo ①/②/⑤ for 3-way forecast",
  },
  lookaheadRedline: { zh: "红线", en: "Redline" },
  lookaheadCollapse: { zh: "收起", en: "Hide" },
  lookaheadExpand: { zh: "30s 前瞻", en: "30s Forecast" },
  lookaheadMeterShort: { zh: "Meter 限流", en: "Meter" },
  lookaheadScrubShort: { zh: "牵引 B3", en: "Scrub B3" },
  lookaheadHybridShort: { zh: "协同削峰", en: "Hybrid" },
  lookaheadCalLabel: { zh: "在线热导 Ĝth", en: "Online Ĝth" },
  lookaheadModePred: { zh: "孪生前瞻 ON", en: "Predictive ON" },
  lookaheadModePassive: { zh: "被动温度计对照", en: "Passive Baseline" },
  lookaheadStaleBackend: {
    zh: "检测到旧版后端，请重启 ./start.sh 加载 30s 预测曲线",
    en: "Stale backend: restart ./start.sh for 30s traces",
  },
  lookaheadPassiveWarn: {
    zh: "⚠ 被动对照：无预演，点「⑤」可见热乒乓振荡",
    en: "⚠ Passive: no lookahead — run ⑤ for ping-pong",
  },
} as const;

export type I18nKey = keyof typeof DICT;

interface LanguageContextValue {
  lang: Lang;
  setLang: (l: Lang) => void;
  toggleLang: () => void;
  t: (key: I18nKey) => string;
}

const LanguageContext = createContext<LanguageContextValue | null>(null);

export function LanguageProvider({ children }: { children: ReactNode }) {
  const [lang, setLangState] = useState<Lang>(() => {
    try {
      const saved = localStorage.getItem("dcn_twin_lang");
      return saved === "en" ? "en" : "zh";
    } catch {
      return "zh";
    }
  });

  const setLang = (next: Lang) => {
    setLangState(next);
    try {
      localStorage.setItem("dcn_twin_lang", next);
    } catch {
      // ignore storage errors
    }
  };

  const toggleLang = () => setLang(lang === "zh" ? "en" : "zh");
  const t = (key: I18nKey) => DICT[key][lang];

  return (
    <LanguageContext.Provider value={{ lang, setLang, toggleLang, t }}>
      {children}
    </LanguageContext.Provider>
  );
}

export function useI18n() {
  const ctx = useContext(LanguageContext);
  if (!ctx) throw new Error("useI18n must be used inside LanguageProvider");
  return ctx;
}
