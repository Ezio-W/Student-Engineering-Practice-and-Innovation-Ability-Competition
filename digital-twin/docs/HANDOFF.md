# 团队协作交接（Day 1 · 协议冻结版）

> 完整版见 `docs/团队协作交付文档.docx`（含封面、排期表、答辩口径）。本文件是仓库内的速查版。
> 版本 v1.0 · 2026-12-12

## 1. 现在到哪一步了

Day 1「协议冻结 + 后端跑通」已完成并自测通过：**24 项断言全绿**。

| 已跑通 | 未做 |
|---|---|
| WebSocket 协议（7 类报文）5 Hz 推送 | 3D 三维机房（Day 2–3） |
| 16 节点 / 20 链路拓扑（2S+4L+8H+Scrubber+Border） | 真实 Mininet + OvS + OpenFlow（Day 5–6） |
| P0-1 DDoS → 限速 / 清洗：丢包 82.3% → 25.0% → 0.0% | 权限 / 登录 / 数据库（不做） |
| P0-2 横向扫描 → U 位定位 → 微隔离 | |
| P1-3 Spine-1 断链重路由：RTT 6.16 → 1.96 ms | |

**一句话**：后端与协议真跑通了，前端照 `protocol.md` 接就行，不必等任何人。

## 2. 十分钟上手

```powershell
cd E:\工创大赛\digital-twin
.\start.cmd                 # 默认 8000；.\start.cmd 8010 换端口
```

- 大屏 → http://127.0.0.1:8000/twin
- iPad → http://127.0.0.1:8000/pad （点「注入 DDoS」应立即看到丢包飙升）

> 本机 PowerShell 执行策略是 `Restricted`，`.\run.ps1` 会被拒绝，所以入口是 `start.cmd`。
> 要用 ps1：`powershell -ExecutionPolicy Bypass -File .\run.ps1 -Port 8000`

## 3. 协议三条规矩

1. 连 `ws://<host>:8000/ws`，前三帧固定：`hello`（静态拓扑）→ `state` → `flows`。
2. `hello.topology` 只读一次并缓存；`state` 只给动态数值。
3. 指令幂等，收尾一律发 `reset`。

| type | 频率 | 用途 |
|---|---|---|
| `hello` | 连接时一次 | 版本、引擎、tick、完整拓扑 |
| `state` | 5 Hz | fabric / policies / attack / scan / racks / nodes / links / alerts |
| `flows` | 5 Hz | OpenFlow 1.3 table 0（含 packet_count） |
| `alert` | 事件 | 告警产生 / 清除，带 scope 物理定位 |
| `ack` / `error` | 1:1 | 指令回执 / 错误码 |
| `command` | 按需 | 9 个动作 |

**两个坑**：

- 告警要双通道：`alert` 只是变化事件，中途连上的客户端靠 `state.alerts` 全量补齐，消失的 id 视为已恢复。
- 单位不换算：字段后缀就是单位（`_gbps _ms _pct _kw _c _s`）。

## 4. 分工（Day 2 起）

| 线 | 目录 | 任务 | 验收 |
|---|---|---|---|
| A 3D 大屏 | `web/twin/` → 新建 `twin3d/` | 程序化生成 8 机柜（42U、冷热通道、桥架）、按 `nodes[].status` 上色、`links[].util_pct` 桥架色阶、工业打光 | 核显 60fps；断网仍可渲染；数值驱动画面 |
| B iPad | `web/pad/` | 视觉打磨、断线重连、锁屏唤醒、成效对比卡自动弹出 | 全屏可用，同步延迟 <100ms |
| C Mininet | `backend/app/engine/mininet_engine.py` | 按 `topo.py` 搭 2S+4L+8H+1Scrubber，ovs-ofctl 限速/隔离/重路由，实现 `NetworkEngine` 六个方法 | iperf3/hping3 真数据；与 sim 一键切换 |
| D 后端/答辩 | `backend/app/`、`docs/` | 扩场景、实测接口、PPT + 6+3 讲稿、断网彩排 | PPT 含原理图、实测对比、半成品边界、V1→V2→V3 |

## 5. 谁都不能破的约定

1. **不改协议字段**（改了要三方同步，等于烧掉联调时间）。
2. **零外网资源**：不用 CDN、在线字体、外链图标（赛场只有手机热点）。
3. **节点 id / 端口 / IP 只在 `topo.py` 定义一次**（`host3 = s2-eth3 = 10.0.2.3`）。
4. **颜色语义固定**：绿正常 / 黄高负载 / 红拥塞 / 紫清洗 / 灰断链。
5. **新依赖进 `_vendor`，不 pip install**（现场断网、评审机无环境）。
6. 页面必须同时支持 `localhost` 与局域网 IP。

契约文件（改动前群里说一声）：`backend/app/protocol.py`、`topo.py`、`engine/base.py`。

## 6. iPad 现场接入

```powershell
ipconfig   # 记下热点网卡 IP
# 管理员 PowerShell，只需执行一次
New-NetFirewallRule -DisplayName "DCN Twin 8000" -Direction Inbound `
  -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private
```

iPad Safari 打开 `http://<笔记本IP>:8000/pad`（可加到主屏幕全屏）。

## 7. 自测

```powershell
$env:PYTHONPATH = "E:\工创大赛\digital-twin\_vendor"
python tests\ws_smoke.py       # 24 项断言
node tools\check_pages.js      # DOM 引用 + 零外网资源检查
```

## 8. 排错

| 现象 | 处理 |
|---|---|
| `.\run.ps1` 报 PSSecurityException | 用 `start.cmd`，或加 `-ExecutionPolicy Bypass` |
| `pip install` 报 PermissionError | 不要 pip，依赖已在 `_vendor` |
| 本机能开、iPad 打不开 | 检查防火墙 8000 入站 |
| iPad 能开但数据不动 | 热点 AP 隔离 / 不同网段 |
| 端口被占 | `start.cmd 8010` |
| 页面连不上 | 看右上角圆点：绿=已连接，红=自动重连中 |

## 9. 交接确认

- [ ] 本地能跑起来，`/twin` 与 `/pad` 都能打开
- [ ] 点「注入 DDoS」后丢包率 0.2 秒内明显上升
- [ ] 清楚协议已冻结，改字段要同步三方
- [ ] 清楚自己这条线 Day 2–3 的交付物与验收标准
- [ ] 确认页面不请求任何外网资源
- [ ] 跑过一次 `tests/ws_smoke.py` 且全绿

文档与实现对不上时，以**实现**为准，并当天反馈给 D 线修正文档。