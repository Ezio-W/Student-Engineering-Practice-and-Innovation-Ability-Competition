# 数据中心数字孪生与 SDN 东西向安全及弹性运维系统

> **2027年第十届中国大学生工程实践与创新能力大赛 · 工程场景数字化赛项**
>
> 面向高密智算中心场景的 **10 Hz 网-热-空三域耦合数字孪生运维平台**：打通 **SDN 流表（OpenFlow 1.3）**、**DCIM 42U 物理空间** 与 **机柜热力学能耗（PUE）**，支持 **PC 3D 大屏 (`/twin`) + iPad 扫码手持端 (`/pad`)** 毫秒级同步与 **Python 仿真 / Ubuntu Mininet+OVS 真机** 一键热切换。

---

## 核心亮点与工程定位

相比现行商用数据中心网络控制器（如华为 CloudFabric + NetEco / 思科 ACI + Nexus Dashboard）在静态逻辑地图与动环设施分域割裂、CMDB 异步拼接漂移及芯片绑定上的痛点，本系统以端口级微隔离与毫秒快切为 DCN 底座，重点构建三大跨域闭环能力：

1. **网-热-空三域耦合的物理前瞻闭环 + 在线自校准 + 防热乒乓**
   - **网络快环与 DCN 底座**：DDoS 洪泛触发 OpenFlow `Meter` 自适应限流；`Spine-1` 断链触发 `OFPGT_FF` 毫秒级倒换至 `Spine-2`（OVS 实测规则下发 `24.4 ms`）。
   - **孪生前瞻热力慢环（30 秒三策略预演 + 在线热导自校准）**：基于 ASHRAE TC 9.9 显热传热方程与 Moore et al. (2005) 空调 COP 曲线，在本轮求解中并行推演 `Meter / Scrub@B3 / Hybrid` 未来 `30 s` 热响应，并实时在线辨识机柜有效热导 $\hat{G}_{\text{th}}$ 漂移：轻载（`3G`）预测安全则省清洗 `100%`；重载（`9G`）在越线前抢先牵引至低温清洗机柜 `Rack-B3 (30.6°C)`，实现 **`0.0 s` 热红线越限（峰值 `33.20°C < 33.8°C`）**；当 `B3` 自身冷却降额 `-25%` 时自动拒绝盲目迁引，启用核心层 **`prio=320` 防热乒乓协同降载**（双柜全程 `< 33.8°C` 零越限）。
2. **端口级零误伤东西向微隔离**
   - 针对内网横向扫描（East-West Scan），直接在 `Leaf` 接入交换机对应物理端口下发 `prio=400` 定向 `DROP` 流表，**100% 阻断失陷主机横向探测，同时同机柜邻近业务主机 0.00% 丢包零误伤**。
3. **双端协同 + 双引擎热切换 + 全离线运行**
   - **双端协同**：支持中英双语切换、物理机房 / 逻辑拓扑 / 热力能耗三视图同步、大屏生成离线二维码，iPad/手机扫码即连 `/pad` 并自动关闭弹窗；支持 `Auto-Pilot` 自动闭环与 4 步手动演示模式互斥切换。
   - **双引擎热切换**：无需重启服务即可在 `Python 仿真引擎` 与 `Ubuntu VM Mininet + OpenFlow 1.3` 真机引擎之间一键切换。
   - **零外网依赖**：前端构建产物与本地二维码/ECharts/Three.js 全部本地化，支持比赛现场无外网局域网离线演示。

---

## 实机界面与消融实验效果

| 3D 物理机房与 DDoS 闭环处置 (`/twin`) | 3D 热力能耗与局部热点视图 (`Thermal / PUE`) |
| :---: | :---: |
| ![3D 物理机房 DDoS 处置](docs/app_screenshots/01_twin_physical_ddos.png) | ![3D 热力能耗与局部热点](docs/app_screenshots/02_twin_thermal_hotspot.png) |
| **42U 机柜 U 位透视与 OpenFlow 1.3 流表** | **iPad 现场手持控制端 (`/pad`)** |
| ![42U 机柜与 OpenFlow 流表](docs/app_screenshots/03_twin_42u_micro_seg.png) | ![iPad 现场控制端](docs/app_screenshots/04_pad_field_console.png) |

### 60 秒五方案消融实验对比（无策略 vs 纯网络 Meter vs 静态清洗 vs 公平被动阈值 vs 孪生前瞻闭环）

| 丢包率与端到端时延对比 | 机柜出风温与 PUE 能效对比 |
| :---: | :---: |
| ![丢包与时延消融对比](docs/charts/ablation_loss_latency.png) | ![温度与 PUE 消融对比](docs/charts/ablation_thermal_pue.png) |

---

## 系统架构与技术栈

```mermaid
flowchart LR
    subgraph Client["双端协同交互层 (React + Three.js + ECharts)"]
        TWIN["PC 3D 大屏 (/twin)<br/>物理/拓扑/热力三视图 + 42U 流表"]
        PAD["iPad 现场端 (/pad)<br/>扫码直连 + 工况注入 + Auto-Pilot"]
    end

    subgraph Gateway["实时网关层 (FastAPI + WebSocket 10 Hz)"]
        WS["dcn-twin/1.0 协议广播<br/>state / flows / alert / ui_sync"]
        SWITCH["双引擎热切换器<br/>SimEngine <-> MininetEngine"]
    end

    subgraph DataPlane["可切换数据平面"]
        SIM["内置 Python 仿真引擎<br/>网-热稳态求解 + CRAC PUE 模型"]
        VM["Ubuntu VM (Mininet + OVS)<br/>OpenFlow 1.3 + iperf3/ping 实测"]
    end

    TWIN <-->|"WebSocket / HTTP"| WS
    PAD <-->|"WebSocket / HTTP"| WS
    WS <--> SWITCH
    SWITCH <--> SIM
    SWITCH <-->|"HTTP :8090"| VM
```

| 层级 | 核心技术 | 说明 |
| :--- | :--- | :--- |
| **前端孪生与遥控** | React 18, TypeScript, Three.js / R3F, ECharts, Tailwind CSS, Vite | `frontend/`，10 Hz 遥测渲染、自由相机与拖拽防误触、离线二维码生成 |
| **后端实时网关** | Python 3.11+, FastAPI, Uvicorn, Pydantic v2, WebSockets | `digital-twin/backend/`，`dcn-twin/1.0` 协议、10 Hz 步进广播、跨端 `ui_sync` |
| **真机数据平面** | Ubuntu 24.04 LTS, Mininet, Open vSwitch (`OpenFlow 1.3`), `iperf3` | `mininet/`，`2 Spine + 4 Leaf + 8 Host + Scrubber + Border` 真实流表下发 |

---

## 快速启动指南

### 环境前置条件

- **Python 3.11+**（需包含 `venv` 与 `pip`）
- **Node.js 18+**（推荐同时安装 `pnpm`，未安装时将自动回退 `npm`）

### Windows 一键启动

1. **直接双击**仓库根目录下的 [`start.bat`](start.bat)，或在终端执行：
   ```powershell
   .\start.bat
   ```
   也支持通过 PowerShell 传入参数（如自动打开浏览器或指定 Mininet 虚拟机地址）：
   ```powershell
   powershell -ExecutionPolicy Bypass -File .\start.ps1 -OpenBrowser
   powershell -ExecutionPolicy Bypass -File .\start.ps1 -MininetUrl http://192.168.14.128:8090
   ```
2. 脚本会自动完成以下工作：
   - 检查并在需要时自动创建 `backend\.venv`，安装 `backend\requirements.txt`；
   - 检查并在需要时自动安装 `frontend\node_modules`；
   - 同时拉起 FastAPI 后端（`0.0.0.0:8000`）与 Vite 3D 前端（`0.0.0.0:5173`），并自动打印本机局域网 IPv4 地址。
3. **局域网 iPad / 手机访问放行（Windows 防火墙仅需执行一次）**：
   以管理员身份打开 PowerShell 执行：
   ```powershell
   New-NetFirewallRule -DisplayName "DCN Twin 5173" -Direction Inbound -Protocol TCP -LocalPort 5173 -Action Allow -Profile Private
   ```

### macOS / Linux 一键启动

首次运行前准备依赖（仅需一次）：

```bash
python3 -m venv backend/.venv
backend/.venv/bin/pip install -r backend/requirements.txt
cd frontend && pnpm install && cd ..
```

随后在仓库根目录一键启动：

```bash
./start.sh
```

### 访问入口

- **PC 3D 孪生大屏**：`http://localhost:5173/twin`
- **iPad / 手机控制端**：`http://<本机局域网IP>:5173/pad`（或点击大屏右上角 **扫码控制** 用手机/iPad 扫码直连）
- **后端健康检查与接口文档**：`http://localhost:8000/api/health`、`http://localhost:8000/docs`

答辩操作顺序、五场处置代价及 iPad 交接见[公屏逐步演示与 iPad 交接](docs/公屏逐步演示方案.md)。下文基准表是历史实验，不代表当前一轮读数。

---

## 可选：对接 Ubuntu 虚拟机真实 Mininet + OpenFlow 1.3

默认启动即运行内置 `Python 仿真引擎`，无需虚拟机即可完整演示全流程。如需演示真实 Linux 网络命名空间与 OVS 流表下发：

1. 在 Ubuntu VM 中按 [`mininet/README.md`](mininet/README.md) 安装 `mininet`、`openvswitch-switch`、`iperf3`、`hping3`；
2. 在 VM 内启动 `sudo python3 mininet/vm_sdn_agent.py`（默认监听 `:8090`）；
3. 宿主机通过环境变量 `MININET_AGENT_URL=http://<VM_IP>:8090`（或 Windows `-MininetUrl` 参数）启动，随后在大屏右上角点击引擎切换即可热切换至 `Mininet + OpenFlow 1.3`。

---

## 核心实测与消融数据摘要

### 1. Ubuntu VM Mininet + OpenFlow 1.3 实测结果（详情见 [`docs/mininet_benchmark.md`](docs/mininet_benchmark.md)）

| 测试场景 | 故障注入后基线 | 策略生效后实测 | 关键验证结论 |
| :--- | :--- | :--- | :--- |
| **DDoS 流量洪泛 (`10G`)** | 丢包 `66.7%` (`ping -c 3` 粒度) / RTT `44.55 ms` | 丢包 **`0.0%`** / RTT **`3.67 ms`** | OpenFlow 流表牵引至 `Rack-B3` 清洗机柜，业务零丢包恢复 |
| **东西向横向扫描 (`h3→h5`)** | 探测包可通 | `h3→h5` 阻断 **`100%`** / `h1→h4` 丢包 **`0.0%`** | 精准端口级微隔离，同机柜对照业务零误伤 |
| **Spine-1 核心断链** | 断链期间丢包 `100.0%` | 重路由后丢包 **`0.0%`** / 规则下发 **`24.4 ms`** | 动态切换 `Spine-2` 备份路径，亚秒级恢复转发 |

### 2. 历史归档：60 秒五方案消融对比（`10 Hz` 可复现，详情见 [`docs/ablation_experiment.md`](docs/ablation_experiment.md)）

以下不是现版成绩。被动基线与当前工况的数值请看[当前版本离线复测](docs/消融当前复测.md)。

| 对比方案 (`10 Hz`) | 9G 丢包率 | 9G 正常峰值 / 超温 | **B3 降额(-25%) 双柜峰值 / 超温** | 9G `A2` 功耗 (PUE) | 3G 清洗占用 | 工程结论 |
| :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **无策略基线** | `84.29%` | `35.72°C / 54.5 s` | `35.72°C / 54.5 s` | `1.71 kW (1.341)` | `0.0%` | ❌ 业务瘫痪 + 过热 |
| **纯网络 Meter 限速** | `1.32%` | **`34.39°C / 54.2 s`** | `34.39°C / 54.2 s` | `1.51 kW (1.311)` | `0.0%` | ❌ 仍超 `33.8°C` 红线 |
| **静态常开清洗** | `0.00%` | `33.20°C / 0.0 s` | **`35.61°C (B3) / 54.4 s`** | `1.18 kW (1.281)` | **`99.3%`** | ❌ 轻载浪费 + B3 降额热乒乓 |
| **公平被动热阈值（无孪生）** | `0.00%` | `33.98°C / 0.2 s*` | **`35.61°C (热乒乓) / 54.3 s`** | `1.18 kW (1.281)` | `0.0%` | ⚠️ 无反事实推演，B3 降额酿热乒乓 |
| **孪生前瞻闭环（本系统）** | **`0.00%`** | **`33.20°C / 0.0 s`** | **`33.43°C (协同) / 0.0 s`** | **`1.18 kW (-21.9%, 1.281)`** | **`0.0%`** | **历史模型结果** |

> *注：第 4 组采用无传感延迟的 `10 Hz` 理想温度计且热惯性压缩 `100×`（`0.2 s ≈ 真实机房 ~20 s` 越限暴露）；在 **B3 降额(-25%)** 工况下，被动温度计因无反事实推演必然引发 `54.3 s` 热乒乓，本系统实现双柜 `0.0 s` 零越限。

---

## 项目目录结构与文档索引

```text
.
├── start.sh                       # macOS / Linux 一键启动脚本
├── start.bat                      # Windows 双击一键启动入口（纯 ASCII）
├── start.ps1                      # Windows PowerShell 引导与双进程守护脚本
├── README.md                      # 项目总览与快速启动文档
├── frontend/                      # React + Three.js + ECharts 3D 数字孪生与 iPad 控制端
├── digital-twin/backend/          # FastAPI + WebSocket 10 Hz 实时网关与双引擎核心
├── backend/                       # 独立 Python venv 与依赖清单 (requirements.txt)
├── mininet/                       # Ubuntu VM Mininet + OpenFlow 1.3 拓扑与 vm_sdn_agent.py
├── docs/                          # 通信协议、Mininet 实测、消融实验、评委 Q&A 与讲稿
└── assets/                        # 工业级 DCIM/SDN 参考图与视觉资产
```

- 版本更新记录：[`CHANGELOG.md`](CHANGELOG.md)（当前版本：**`v1.3`**）
- 核心创新与 DCN 架构对比白皮书：[`docs/核心创新点与现行DCN架构深度对比白皮书.md`](docs/核心创新点与现行DCN架构深度对比白皮书.md)
- 通信协议规范：[`docs/protocol.md`](docs/protocol.md) / [`digital-twin/protocol.md`](digital-twin/protocol.md)
- Mininet 真机实测记录：[`docs/mininet_benchmark.md`](docs/mininet_benchmark.md)
- 60 秒消融实验报告：[`docs/ablation_experiment.md`](docs/ablation_experiment.md)
- 评委高频拷问与答辩库：[`docs/judge_qa_and_audit.md`](docs/judge_qa_and_audit.md)
- 团队作战手册与答辩全案：[`团队作战手册.md`](团队作战手册.md)、[`docs/校赛答辩PPT大纲与6分钟讲稿.md`](docs/校赛答辩PPT大纲与6分钟讲稿.md)
