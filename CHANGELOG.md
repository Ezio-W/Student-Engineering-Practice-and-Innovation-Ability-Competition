# 更新日志 (Changelog)

本项目遵循语义化版本规范，记录数据中心数字孪生与 SDN 运维平台的主要迭代历程。

---

## [v1.3] - 2026-12-19 · 五场逐步演示、真机读数与 iPad 业务验证

### 新增
- 公屏五场逐步演示：支持前后翻页、自主切换视图和快照回放；按场展示处理动作、处置代价、业务结果及分阶段计时。
- Mininet 读回实际生效限速，并量化 B3 接收流量、Spine 入口丢弃量与 UDP 业务丢包。限速读回独立于业务探测发布。
- iPad 保留自动处置和 30 秒前瞻，新增正常业务「日常／高峰」和容量验证，可对比无故障与本地限流后的最高达标吞吐。
- 更新离线 HTML 答辩稿及操作文档；A2 用单场 VM 快照区分入口丢弃与业务丢包，A4 提供被动温度计离线对照（快捷键 `4`）。

### 变更与修复
- 本地限流和协同削峰根据 VM 限速前流量动态调整。协同削峰只限 B4 接入 Spine 的入口，不额外收紧 h3 出口。
- 移除 4.5–5.5 Gbps 的 Meter 特判；正式公屏和 iPad 不提供被动温度计切换。离线消融恢复被动热阈值对照，并保留温度硬联锁。
- 快照区分指令往返、前瞻求解、本机校验、OVS 下发及复测等待。旧快照缺计时口径或读数时不补值；9G 清洗以连续多轮 UDP 探测验收。
- 新增离线回归测试，覆盖被动对照、5 Gbps 策略选择与快照证据口径。

### 升级说明
- 真机使用需同步 VM 代理并重启 VM 代理、Mac 后端；历史基准、热模型结果和本轮网络实测分开使用。发布版答辩入口为 `output/presentation/index.html`，旧 PPTX 不作为本版演示稿。

---

## [v1.2] - 2026-12-17 · 第一性原理热前瞻、防热乒乓、GB 50174 冷通道与离线交互答辩套件

### 新增 (Added)
- **第一性原理物理热模型 + `0.89 ms` 三策略前瞻推演**（`digital-twin/backend/app/engine/sim.py`, `protocol.py`）：
  - 全面替换经验系数，采用 ASHRAE TC 9.9 显热传热方程（$G_{\text{th}} = 0.1471\text{ kW/K}, T_{\text{in}}=24.0^\circ\text{C}$）、Dell PowerEdge R760 SPECpower_ssj2008（`251–750 W`）、Cisco Nexus 93180YC-FX3（`375–600 W`）、NDSS 2020 *Poseidon* 清洗功耗（`600 W + 12.5 W/Gbps`）与 Moore et al. (USENIX ATC 2005) CRAC COP PUE 曲线。
  - 新增 `0.89 ms` 30s 并行情景推演（`_rollout_policy` / `_compute_twin_forecast`），覆盖 `Meter 限流`、`牵引 B3 清洗`、`协同削峰` 三条候选轨迹，并内置独立于预测的**实测硬联锁（`≥ 33.8°C` 强制兜底）**。
- **在线热导自校准 & 防热乒乓协同降载 (`prio=320`)**：
  - 新增 `TwinCalibration` 在线辨识各机柜有效热导 $\hat{G}_{\text{th}}$ 与 `RMSE`（`A2 -8%` 风道退化下 5s 识别并在 `3.0G` 准确压低峰值至 `33.61°C`）。
  - 新增 `hybrid_guard`（OpenFlow `prio=320`, `cookie=0x3ed`）上游削峰协同降载：`B3` 散热降额 `-25%` 遭遇 `9.0G` 攻击时拒绝盲目牵引（避免 `B3` 烧至 `35.61°C` 热乒乓），将双柜压回 `33.32°C / 32.84°C`（`0.0 s` 零越限，`PUE 1.292`）。
- **可复现消融脚本与扩展实证**（`digital-twin/tools/run_ablation.py`）：
  - 一键跑通 `10 Hz` 五方案消融（无策略 / 纯 Meter / 静态常开清洗 / 公平被动温度计 / 孪生前瞻）、`B3 -25%` 防热乒乓对照、26 组单因子 OAT 敏感度扫描与 6 组 Plant–Twin 失配验证。
- **前端 30s 前瞻 HUD & 现场 A/B 对照**（`frontend/src/components/LookaheadPanel.tsx`, `TwinPage.tsx`, `PadPage.tsx`）：
  - 3D 视口左上角新增可折叠 7 点 30s 预测曲线 HUD，支持攻击中一键热切 `孪生前瞻 ON ↔ 被动温度计对照`；顶部新增第 5 张「双柜热安全 A2/B3」KPI 卡片与热乒乓真红警；Pad 端内置 6 键「6 分钟剧本」。
- **100% 离线 HTML5 交互答辩课件与学术溯源**（`output/presentation/index.html`, `output/presentation/assets/katex/`）：
  - 构建 8 页主线 + 3 页备用（A1–A3）纯离线交互课件，本地化部署 **KaTeX v0.19.1**（CSS + JS + 60 字体文件，0 外网请求）预渲染标准 LaTeX 公式；新增 P2「水面之上 ↔ 潜入水下」60fps 两层垂直下潜动画与 IEEE 文献脚注。

### 优化与变更 (Changed)
- **GB 50174 / ASHRAE 面对面冷通道重构**（`frontend/src/components/scene/`）：前排 `Row A` 机柜整体旋转 `180°` 与后排 `Row B` 面对面构成封闭冷通道；新增双开多孔后门、顶后状态灯、冷通道进风与真后排热通道排热流线，同步拉远聚焦机柜视角并精简界面文案约 `50%`。
- **Mininet 真机同构与边界修正**（`mininet/vm_sdn_agent.py`, `digital-twin/backend/app/engine/mininet.py`）：补齐 `0x3ed (prio=320)` `mitigate_hybrid` 下发并修复 OVS 边界入口 policing 导致的 `60%` 丢包问题。
- **工程文档、PPT 与实机截图全同步**：
  - 新增并扩充 [核心创新点与现行DCN架构深度对比白皮书.md](docs/核心创新点与现行DCN架构深度对比白皮书.md)、更新 [judge_qa_and_audit.md](docs/judge_qa_and_audit.md) 至 **Q34**（补充边界之后定位、现行 DCN 分域处置对比、商用 DCIM 物理定位边界及文献 DOI 核验）。
  - 重拍 5 张 `v2.0` 实机截图（含 `05_twin_antipingpong.png`），重构陶瓷白 11 页 `校赛答辩PPT.pptx` 及三份答辩 PDF。
  - 前端版本（`frontend/package.json`）升级至 `1.2.0`。

### 修复 (Fixed)
- 修复被动阈值对照因 `2.0 s / +0.4°C` 人为延迟导致的失真，改用对称零延迟触发使 `B3 -25%` 真实再现 `A2↔B3` 热乒乓（`7` 次翻转）。
- 修复 `hybrid_guard` 缓解后前端 MTTR 计时器未冻结问题（`useDigitalTwin.ts` 补齐 `ddosHybridVerified` 状态锁）。
- 清除跨文档旧参数残留（`5 Hz` / `0.58 ms` / `4G 省清洗` 统一为 `10 Hz` / `0.89 ms` / `3G 省清洗`）并剔除无法溯源的行业百分比引用。

---

## [v1.1] - 2026-12-14 · 工业级 PBR 3D 机房重构与双视角巡检升级

### 新增 (Added)
- **模块化工业级 3D 场景架构**（`frontend/src/components/scene/`）：
  - `constants.ts`：定义 `16.0m × 12.0m`（`192 m²`）机房大厅坐标、设备碰撞盒（AABB）与第一人称巡检机位。
  - `textures.ts`：纯离线生成并缓存防静电地板、穿孔送风地板、六角蜂窝网门 Alpha、1U 交换机/2U 服务器面板、吸音吊顶与 `NETCOL CRAC` HMI 触控屏 PBR 贴图。
  - `DataCenterRoom.tsx`：构建架空地板金属支腿剖面、冷通道/接入区穿孔地板、玻璃冷通道封闭天窗与**接近自动感应开启的双开推拉玻璃门**、钢制梯级桥架及工业黄光纤走线槽；进入第一人称模式时自动补全四面墙体与吸音吊顶灯槽。
  - `ServerRack42U.tsx`：真实多部件 42U 机柜（19 英寸立柱、1U ToR 交换机 3D 立体青/黄跳线、8 台 2U 服务器与铝制拉手、聚焦或走近自动平滑摆开 100° 的铰链六角蜂窝网门、`18U · host-3` 靶向高亮）。
  - `FiberLinksAndThermal.tsx`：GLSL 槽道光脉走线与热力 CFD 地板下静压箱冷风流线、机柜体积热羽流。
  - `CameraRig.tsx`：实现「全景俯瞰 ↔ 第一人称巡检」双视角控制器（快捷键 `V` 切换）。
- **高拟真精密空调与配电柜**：
  - 新增 `CRAC-01` / `CRAC-02`（减震底座、深灰倒角立柱、双开检修门与锁扣、10 片倾斜铝制百叶、双 EC 离心风机护网与实时旋转叶轮、离线 `NETCOL CRAC` HMI 屏、红黄主电源隔离开关、蓝红冷冻水管路与压力表）及 `PDU-01` 配电柜。
- **第一人称沉浸式巡检**：支持 `WASD` / 方向键防碰撞漫游（`Shift` 加速）、左键拖拽环顾、滚轮前后步进，并提供 `冷通道入口` / `冷通道内部` / `检视 Rack-A2` / `精密空调区` 4 个一键机位。
- **预期效果图对比集**：新增 `assets/previews/` 存放工业写实物理/热力 CFD/42U 特写预期图与改造对比说明。

### 优化与变更 (Changed)
- 机房面积扩容至 **`16.0m × 12.0m`（`192 m²`）**、层高抬升至 **`3.85 m`**、中央冷通道净宽扩至 **`3.02 m`**，大幅提升全景与漫游空间感。
- 重构 `DataCenterScene.tsx` 渲染管线：采用纯离线程序化 `<Environment>` + `<Lightformer>` IBL 环境反射、`ACESFilmicToneMapping` 与 `ContactShadows`，保持 **零外部 CDN 请求**。
- 移除旧版程序化黑盒的发光 `<Edges>` 描边，热力视图由半透明发光方块升级为**哑光工程素模 + 冷热风道流线与热羽流**。
- 补充 `frontend/src/i18n/i18n.tsx` 双视角与巡检机位中英双语词条；前端版本升级至 `1.1.0`。

---

## [v1.0] - 2026-12-13 · 校赛基线初始发布

### 核心能力
- **10 Hz 网-热-空三域耦合后端**（`digital-twin/backend/`）：FastAPI + WebSocket `dcn-twin/1.0` 协议、CRAC 局部热点 PUE 惩罚模型、Auto-Pilot 快慢双闭环自动处置。
- **双引擎一键热切换**：支持内置 `Python 仿真引擎` 与 `Ubuntu VM Mininet + OpenFlow 1.3`（`mininet/vm_sdn_agent.py`）无缝切换，含无损增量复位与 `OFPGT_FF` 毫秒级倒换。
- **双端协同交互**：PC 3D 大屏（`/twin`）与 iPad 扫码手持端（`/pad`）毫秒级同步，支持 4 步手动演示、42U 与 OpenFlow 三级流表检视、离线二维码直连与全离线 Windows (`start.bat`/`start.ps1`) / macOS (`start.sh`) 一键启动。
