# 更新日志 (Changelog)

本项目遵循语义化版本规范，记录数据中心数字孪生与 SDN 运维平台的主要迭代历程。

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
