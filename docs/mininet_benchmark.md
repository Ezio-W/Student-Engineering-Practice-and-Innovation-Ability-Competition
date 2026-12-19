# Ubuntu VM Mininet + OpenFlow 1.3 实测对比数据（PPT 证据留存）

> **测试环境**：Ubuntu 24.04 LTS (`192.168.14.128`) · Mininet + Open vSwitch 3.3.9 (`OpenFlow13`) · `2 Spine + 4 Leaf + 8 Host + 1 Scrubber + 1 Border`
> **链路规格**：主机接入链路 `10 Mbps (0.3ms, queue=35)` · 核心汇聚链路 `50 Mbps (0.5ms)` · 真实发包工具 `iperf3` + `ping`
> **测量口径说明**：下表为历史 Round 2 数据，当时使用 `ping -c 3`，`66.7%` 表示 3 个探测包丢了 2 个。当前公屏使用 UDP 业务探测，`h1→h3` 日常默认每轮 625 包，不能把两种口径当作同一组结果。重路由 `24.4 ms` 是当时的规则下发耗时，不等于业务中断时间。当前操作和指标口径见[公屏逐步演示与 iPad 交接](公屏逐步演示方案.md)。

---

## 一、全场景实测对比表（Round 2 真实采样）

| 测试阶段 | 关键操作与 OpenFlow 1.3 流表 | `h1 → h3` RTT (ms) | `h1 → h3` 丢包率 | `h3 → h5` 丢包率 | 同机柜 `h1 → h4` 丢包率（对照） |
| :--- | :--- | :---: | :---: | :---: | :---: |
| **1. 正常基线** | `cookie=0x10, prio=10/20` 基础转发流表 | **4.21 ms** | **0.0%** | **0.0%** | **0.0%** |
| **2. 外部 DDoS 洪泛（多梯度）** | `border → h3` `3G / 6G / 15G` 真实 UDP 洪泛 | **44.46 / 44.55 / — ms** | **66.7% / 66.7% / 100.0%** | — | **0.0%** |
| **3. 清洗牵引生效** | `sp1` 下发 `cookie=0x3e9, prio=300` 重定向至 `scrubber`（实测命中 **`10,644 pkts / 15.86 MB`**） | **3.67 ms** | **0.0%** | — | **0.0%** |
| **4. 内网横向扫描** | 失陷主机 `h3 (10.0.2.3)` 向相邻机柜 `h5 (10.0.3.5)` 连续探测 | — | — | **0.0%** (探测畅通) | **0.0%** |
| **5. 端口级微隔离生效** | `s2` 下发 `cookie=0x3eb, prio=400, in_port=3, nw_src=10.0.2.3, actions=drop`（实测拦截 `77 pkts`） | — | — | **100.0%** (彻底阻断) | **0.0%** (**零误伤！**) |
| **6. Spine-1 核心断链** | `sp1` 全部上联端口 `down` + 清空流表 | **—** (不可达) | **100.0%** | — | — |
| **7. Spine-2 动态重路由** | `s1..s4` 下发 `cookie=0x3ec, prio=15, actions=output:2` 切至 `Spine-2`（实测命中 `12 pkts`） | **4.24 ms** | **0.0%** | — | **0.0%** |

---

## 二、真实 OVS OpenFlow 1.3 流表抓包快照（`ovs-ofctl -O OpenFlow13 dump-flows`）

### 1. DDoS 清洗牵引流表（交换机 `sp1`）
```text
OFPST_FLOW reply (OF1.3) (xid=0x2):
 cookie=0x3e9, duration=3.641s, table=0, n_packets=10644, n_bytes=15859560, priority=300,ip,nw_src=10.0.252.1,nw_dst=10.0.2.3 actions=set_field:00:00:00:00:fd:01->eth_dst,set_field:10.0.253.1->ip_dst,output:6
 cookie=0x10, duration=12.822s, table=0, n_packets=21218, n_bytes=31538082, priority=10,ip,nw_dst=10.0.2.0/24 actions=output:2
```

### 2. 东西向端口级微隔离流表（交换机 `s2`）
```text
OFPST_FLOW reply (OF1.3) (xid=0x2):
 cookie=0x3eb, duration=3.634s, table=0, n_packets=77, n_bytes=7546, priority=400,ip,in_port=3,nw_src=10.0.2.3 actions=drop
 cookie=0x10, duration=8.732s, table=0, n_packets=12, n_bytes=1176, priority=20,ip,nw_dst=10.0.2.4 actions=set_field:00:00:00:00:02:04->eth_dst,output:4
```

### 3. Spine-1 故障 ECMP 动态重路由流表（交换机 `s1`）
```text
OFPST_FLOW reply (OF1.3) (xid=0x2):
 cookie=0x10, duration=11.782s, table=0, n_packets=21, n_bytes=2058, priority=20,ip,nw_dst=10.0.1.1 actions=set_field:00:00:00:00:01:01->eth_dst,output:3
 cookie=0x3ec, duration=4.155s, table=0, n_packets=12, n_bytes=1176, priority=15,ip actions=output:2
```

---

## 三、答辩关键结论（直接可用于 PPT）

1. **P0 场景一（DDoS 清洗牵引）**：真实 UDP 洪泛导致目标服务器业务 RTT 从 `4.21 ms` 恶化至 `44.55 ms`（`15G` 梯度下 `100%` 丢包）；通过 OpenFlow 1.3 高优先级流表（`prio=300`）将 `10,644` 个攻击包（`15.86 MB`）改道至 `Rack-B3` 清洗节点后，RTT 恢复至 `3.67 ms`、丢包率降至 `0.0%`。
2. **P0 场景二（东西向端口微隔离）**：在 `s2` 精准下发端口级 `DROP` 流表（`prio=400`）后，`h3 → h5` 横向探测被 `100.0%` 阻断，而同机柜正常业务主机 `h4` 丢包率始终为 `0.0%`。
3. **P1 场景三（Spine 断链动态重路由）**：`Spine-1` 全断后跨机柜丢包 `100.0%`；下发 `prio=15` 备份路径流表后，通信平滑迁移至 `Spine-2`，`4.24 ms` 低时延与 `0.0%` 丢包秒级恢复。
