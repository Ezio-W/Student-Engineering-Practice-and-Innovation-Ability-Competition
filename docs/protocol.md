# 前后端与双引擎通信协议规范（Protocol v1.0）

## 1. 物理机房与逻辑拓扑 1:1 映射

| 机柜 ID | 排/列 | 角色 | 包含设备（42U 坐标） | 逻辑 IP / 端口说明 |
| :--- | :--- | :--- | :--- | :--- |
| **Rack-A1** | 前排 1 | Leaf 接入机柜 | `s1` (40U), `h1` (18U), `h2` (16U) | `h1: 10.0.1.1`, `h2: 10.0.1.2` |
| **Rack-A2** | 前排 2 | Leaf 接入机柜（主演示靶点） | `s2` (40U), `h3` (18U), `h4` (16U) | `h3: 10.0.2.3` (`s2-eth3`), `h4: 10.0.2.4` (`s2-eth4`, 对照正常业务) |
| **Rack-A3** | 前排 3 | Leaf 接入机柜（扫描目标） | `s3` (40U), `h5` (18U), `h6` (16U) | `h5: 10.0.3.5`, `h6: 10.0.3.6` |
| **Rack-A4** | 前排 4 | Leaf 接入机柜 | `s4` (40U), `h7` (18U), `h8` (16U) | `h7: 10.0.4.7`, `h8: 10.0.4.8` |
| **Rack-B1** | 后排 1 | Spine-1 核心汇聚 | `sp1` (40U) | 核心上联汇聚交换机 1 |
| **Rack-B2** | 后排 2 | Spine-2 核心汇聚 | `sp2` (40U) | 核心上联汇聚交换机 2（热备/负载分担） |
| **Rack-B3** | 后排 3 | 安全清洗中心 | `scrubber1` (24U) | `10.0.99.10`（承接 SDN 牵引的 DDoS 恶意流量） |
| **Rack-B4** | 后排 4 | 边界出口网关 | `edge1` (40U) | `10.0.0.254`（外部北向流量入口） |

---

## 2. REST 接口

- `GET /api/health`：返回服务健康状态、当前引擎模式与局域网访问地址。
- `GET /api/state`：返回完整 `SystemSnapshot`。
- `POST /api/command`：接收 `CommandRequest` 并立即通过 `/ws` 广播最新 `SystemSnapshot`。
- `POST /api/engine`：热切换引擎 `{"mode": "simulator" | "mininet", "controller_url": "http://192.168.56.101:8080"}`。

---

## 3. WebSocket `/ws` 双向协议

- **服务端 → 客户端（每秒 1 次 + 每次指令触发立即推送）**：
  ```json
  {
    "type": "snapshot",
    "data": { "...SystemSnapshot..." }
  }
  ```
- **客户端 → 服务端**：
  ```json
  {
    "action": "inject_scenario | set_attack_rate | set_meter_limit | toggle_scrubber | toggle_micro_segmentation | toggle_dynamic_reroute | set_view_mode | focus_rack | reset",
    "value": "ddos | east_west_scan | spine_failure | normal | true | false | 40 | 500 | physical | xray | Rack-A2 | null"
  }
  ```
