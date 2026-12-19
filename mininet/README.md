# Ubuntu 虚拟机 Mininet + SDN 控制器部署指南

本目录脚本用于在 Ubuntu 虚拟机中运行真实的 **OpenFlow 1.3 + Leaf-Spine 8 机柜拓扑**，并与宿主机（Mac）的 FastAPI 网关对接。

## 1. 环境安装（Ubuntu 22.04 / 24.04）

```bash
sudo apt update
sudo apt install -y mininet openvswitch-switch iperf3 hping3 python3-pip
pip3 install os-ken
```

## 2. 启动顺序

1. **终端 1：启动 OS-Ken SDN 控制器（开放 6653 OpenFlow 与 8080 REST）**
   ```bash
   cd mininet/
   osken-manager sdn_controller.py --ofp-tcp-listen-port 6653 --wsapi-port 8080
   ```

2. **终端 2：启动 Leaf-Spine 拓扑**
   ```bash
   sudo python3 topo_leaf_spine.py
   ```

3. **宿主机对接**：
   - 将虚拟机网卡设为桥接或 Host-Only（假设 VM IP 为 `192.168.56.101`）。
   - 在大屏前端右上角点击引擎切换按钮，或调用 `POST /api/engine` 传入 `{"mode": "mininet", "controller_url": "http://192.168.56.101:8080"}` 即可热切换。

## 3. PPT 实测采数命令（Mininet CLI 内执行）

- **正常业务基准吞吐**：
  `h4 iperf3 -s &`
  `h1 iperf3 -c 10.0.2.4 -t 20`
- **DDoS 洪泛 + 清洗对照**：
  `h1 hping3 -S -p 80 --flood 10.0.2.3`
- **东西向扫描 + 微隔离验证**：
  `h3 ping -c 10 10.0.3.5`（开启微隔离后 `h3 -> h5` 丢包 100%，同时 `h1 -> h4` 丢包 0%）

## 逐步演示：虚拟机防御计时

将 `vm_sdn_agent.py` 和 `defense_timing.py` 一起同步至虚拟机，使用同一随机值配置
虚拟机代理和 Mac 后端的 `DEFENSE_TIMING_TOKEN`，然后重启两个服务。按原方式启动代理；
Mac 仍用仿真引擎开始逐步演示。如虚拟机地址不同，启动 Mac 后端时设置
`MININET_AGENT_URL=http://<虚拟机 IP>:8090`。请在私有 Host-Only 网络中使用。

每场走到「执行处置」时，虚拟机在临时无外接端口的 OVS 网桥上安装一条测试规则，
查回确认存在后返回单次毫秒读数，再清理网桥。公屏将它和仿真耗时分开显示。
读数包含下发和查询，不含网桥准备、HTTP 往返或讲解停顿；不会注入流量，
也不代表业务链路恢复时间。未启用、未联通或无法确认时，不展示数字。

### 本机已部署的 SSH 方式
虚拟机上的 `dcn-defense-timing.service` 只监听 `127.0.0.1:8091`；原 Mininet 服务不变。
本机使用未纳入版本控制的项目根目录 `.defense-timing.token` 认证。若终端会话或 Mac 重启导致隧道断开，在本机恢复隧道：

```sh
ssh -NT -o ExitOnForwardFailure=yes -o ServerAliveInterval=20 \
  -L 127.0.0.1:18091:127.0.0.1:8091 mac11@192.168.14.128
```

使用这种方式时不要另行设置 `DEFENSE_TIMING_TOKEN`，以便后端自动使用本机隧道。

### 答辩场景快照
把实验已保存的五场观测整理为 JSON，在启动后端时设置
`DCN_JUDGE_RECORDING` 为文件绝对路径（默认 `digital-twin/judge-recording.json`）。
打开原公屏的「逐步演示」，有该文件时直接载入，不访问虚拟机。
未配置快照时，Mininet 模式不会拿当前网络基线冒充场景结果。

文件层次：根对象 `version: 1`、`scenes` 数组。场景按
`9g, 3g, b3-derated, lateral, spine` 排列，每个包含 `id`、`run_id`、`steps`。
每个 `steps` 数组按 `detect, locate, evaluate, apply, verify` 排列。
每步包含 `step`、`title`、`detail`、当步记录的 `ms`、`network`。部分历史阶段为模型或固定值，不能统一说成实际耗时。
`network` 可填该步实际获得的 `loss_pct`、`rtt_ms`、`throughput_mbps`、`flow_count`，
不要用预设或其他场次的读数填缺失字段。每场累计由该场各步耗时求和。新版根对象带 `timing_schema: measured-v1`，逐步用 `timing_basis` 区分指令往返、求解、校验、OVS 下发和复测等待；未标口径的旧时间不在公屏显示。

### 实时公屏：上限、丢弃量、业务结果分开看

| 数据 | 来源及范围 |
|---|---|
| 限速前实测流量 | B4 的两个出口发送字节增量，用于 VM 动态调整；不是 iPad 强度设定值 |
| Spine 入口上限 | OVS 读回 `sp1-eth5` / `sp2-eth5` 的生效值，单位 Mbps／端口 |
| 入口丢弃量 | 两个接口的 Linux `tc` ingress police 动作 `stats.drops` 增量之和除以采样间隔，单位包/秒；计数器不可用、重建或策略切换时不补 0 |
| h3 共享出口上限 | A2 的 `s2-eth3` HTB 类上限。Meter 会调整它；协同削峰只限 Spine 入口，并恢复 h3 标称上限 |
| 业务丢包 | `h1→h3` UDP 探测；扫描时改看 `h1→h4` 对照。与入口限速器丢弃量不是同一个统计口径 |
| B3 实收 | B3 两个接入口接收字节增量，单位 Mbps；温度和 PUE 仍为模型 |

限速读回单独发布，不必等 UDP 探测与 RTT 完成。要让逐步演示反映新增字段，需部署更新后重新采集；支持 `border_policer_drop_pps`、`border_offered_mbps`、`border_ingress_cap_mbps`、`h3_egress_cap_mbps`、`h3_nominal_cap_mbps`、`scrub_rx_mbps` 等可选字段。旧快照不补写。

### 现场更新与验收

在 Mac 的项目根目录将 `mininet/vm_sdn_agent.py` 同步到 VM 原代理目录（现有部署是 `/home/mac11/dcim_mininet/`），按原方式重启代理，不另启动第二份。Mac 重启 `start.sh` 后切到 Mininet 并刷新 iPad。先只读检查 `/api/telemetry` 和公屏：有生效限速、入口丢弃字段和独立的 UDP 探测结果；旧代理或缺字段时不算验收通过。容量对比按[演示方案](../docs/公屏逐步演示方案.md)预先彩排。最新功能的现场结果以当轮观测为准，不引用历史基准填数。
