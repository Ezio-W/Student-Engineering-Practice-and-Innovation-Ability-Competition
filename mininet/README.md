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
