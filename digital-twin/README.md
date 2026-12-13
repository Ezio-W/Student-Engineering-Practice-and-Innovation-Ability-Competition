# 数字孪生 + SDN 东西向安全与弹性运维系统 · 后端原型

> 对应《团队作战手册》**12/11 Day 1：协议冻结 + 后端跑通**
> 验收标准（手册原文）：确定 WebSocket JSON 协议（节点、链路、U 位、流表、告警、指令）；
> FastAPI + 内置仿真器上线，用 iPad 连手机热点成功访问并收到推送。

## 现在有什么

| 交付物 | 位置 | 说明 |
|---|---|---|
| 协议说明书 | [`protocol.md`](protocol.md) | **唯一权威**，前端/Mininet 都按它实现 |
| 协议模型 | `backend/app/protocol.py` | Pydantic 模型，字段与文档一一对应 |
| 拓扑常量 | `backend/app/topo.py` | 2 Spine + 4 Leaf + 8 Host + Scrubber + Border，Day 5 Mininet 复用同一份 |
| 引擎接口 | `backend/app/engine/base.py` | 6 个方法，Day 6 真引擎按此实现即可热切换 |
| 纯 Python 仿真器 | `backend/app/engine/sim.py` | P0 三场景 + 功耗/温升/PUE，公式写在文件头 |
| 网关 | `backend/app/main.py` | 5 Hz 广播、指令通道、`/twin` `/pad` 托管 |
| 大屏联调页 | `web/twin/index.html` | Day 1 数值联调用，Day 2 起换 Three.js |
| iPad 控制端 | `web/pad/index.html` | 大按钮 + 滑块 + 成效对比卡，现场可直接给评委 |
| 冒烟测试 | `tests/ws_smoke.py` | 24 项断言，覆盖 P0 闭环（已全绿） |
| 离线依赖 | `_vendor/` | 14 个 wheel 解包，零外网、零 pip、零管理员 |
| 启动入口 | `start.cmd` / `run.ps1` | `.cmd` 不受 PowerShell 执行策略限制 |
| 团队交接文档 | [`docs/团队协作交付文档.docx`](docs/团队协作交付文档.docx) | 给队友看的 9 页交接版；仓库内速查版 `docs/HANDOFF.md` |
| 演示截图 | `docs/screenshots/` | P0 攻击/清洗前后对比 + iPad 端，PPT 留证素材 |

## 快速启动

```powershell
cd E:\工创大赛\digital-twin
.\start.cmd                # 默认 8000；.\start.cmd 8010 换端口
```

> **为什么有 `start.cmd`**：这台机器的 PowerShell 执行策略是 `Restricted`，
> 直接 `.\run.ps1` 会被拒绝（`PSSecurityException`）。`start.cmd` 不受该策略限制，双击即可。
> 想用 PowerShell 版本：`powershell -ExecutionPolicy Bypass -File .\run.ps1 -Port 8000`。

启动后黑窗口会把**真实端口**和**本机各网卡地址**都打印出来：

- 8000 被占时自动改用 8001、8002…（最多试到 8011），不会报 `address already in use`；
- `[2]` 那几行就是 iPad 该输的地址，挑与手机同一网段的那个；
- 关掉这个窗口 = 停止服务，所以演示时别关。

浏览器打开 `http://127.0.0.1:8000/twin` 与 `http://127.0.0.1:8000/pad`。

### iPad 现场接入（手册要求的验收动作）

1. 笔记本与 iPad 连**同一手机热点**；
2. `ipconfig` 找到笔记本热点网卡 IP（通常是 `192.168.x.x`）；
3. **一次性**放行防火墙入站（管理员 PowerShell，只需执行一次）：

```powershell
New-NetFirewallRule -DisplayName "DCN Twin 8000" -Direction Inbound `
  -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private
```

4. iPad Safari 打开 `http://<笔记本IP>:8000/pad`，加到主屏幕即可全屏（PWA 外壳）；
5. 大屏笔记本同时打开 `/twin`。iPad 点"注入 DDoS"，大屏 5 Hz 内跳数、告警定位到 `Rack-A2 / 18U / s2-eth3`。

## 自测

```powershell
# 服务已启动的前提下
$env:PYTHONPATH = "$PWD\_vendor"
python tests\ws_smoke.py
```

覆盖：握手 → 基线 → DDoS(82% 丢包) → Meter 2G(25%) → 清洗(0%) → 横向扫描告警 → 微隔离 DROP → Spine1 断链(RTT 6.16ms) → 重路由(1.96ms) → 引擎切换占位。

页面静态检查（无浏览器依赖）：

```powershell
node tools\check_pages.js      # 校验 DOM id 引用与"零外网资源"
```

## 目录

```
digital-twin/
├─ backend/app/
│  ├─ protocol.py      报文模型（真源）
│  ├─ topo.py          拓扑常量
│  ├─ engine/base.py   NetworkEngine 接口
│  ├─ engine/sim.py    仿真引擎
│  └─ main.py          FastAPI 网关
├─ web/{twin,pad,shared}/
├─ tests/ws_smoke.py
├─ tools/{vendor.py,check_pages.js}
├─ _vendor/            离线依赖（勿提交到 git 之外的地方随意改动）
├─ protocol.md
├─ requirements.txt
├─ start.cmd           双击可用（不受执行策略限制）
└─ run.ps1
```

## 依赖策略（为什么有 `_vendor`）

现场不允许依赖外网。这里的做法是：`tools/vendor.py` 从 PyPI 拉**固定版本**的 wheel 并解包到 `_vendor/`，
启动时用 `PYTHONPATH` 挂上。不 pip 安装、不污染系统 Python、不需要管理员权限。
换机器时要么整个目录拷走（`_vendor` 已包含），要么联网跑一次 `python tools/vendor.py`。

## 与后续 Day 的接口

- **Day 2–3（3D / DCIM 面板）**：吃 `hello.topology` 建静态模型，吃 `state.nodes[].u / rx_gbps / status` 驱动颜色与流向，吃 `alert.scope` 定位高亮。协议不动。
- **Day 4（iPad 联调）**：`/pad` 已可用，届时只做视觉打磨与断线重连验收。
- **Day 5–6（Mininet）**：新增 `backend/app/engine/mininet_engine.py` 实现同一接口，`set_engine` 切换；协议与前端零改动。
- **Day 7（PPT）**：`protocol.md` 第 4 节的指标口径可直接做成"工程原理"页。

## 已知边界（答辩要主动说）

- 仿真器是**可解释的工程数学近似**，不是抓包实测；真实数据由 Day 5–6 的 Mininet 实测补齐。
- 温升/PUE 是稳态经验公式，没有热力学 CFD；手册已把精细热仿真列入 P1/半成品边界。
- 尚未做鉴权（手册明确不做登录），服务默认只应在热点局域网内监听。
