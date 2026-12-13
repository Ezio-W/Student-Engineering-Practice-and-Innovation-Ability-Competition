"""Leaf-Spine 8-Rack Data Center Topology for Mininet (OpenFlow 1.3).

Mapping to 3D Digital Twin:
- Rack-A1: s1, h1 (10.0.1.1), h2 (10.0.1.2)
- Rack-A2: s2, h3 (10.0.2.3 - DDoS/Compromised), h4 (10.0.2.4 - Healthy control)
- Rack-A3: s3, h5 (10.0.3.5 - Scan target), h6 (10.0.3.6)
- Rack-A4: s4, h7 (10.0.4.7), h8 (10.0.4.8)
- Rack-B1: sp1 (Spine-1)
- Rack-B2: sp2 (Spine-2)
- Rack-B3: scrubber1 (10.0.99.10)
- Rack-B4: edge1 (10.0.0.254)
"""

from mininet.cli import CLI
from mininet.link import TCLink
from mininet.log import setLogLevel
from mininet.net import Mininet
from mininet.node import OVSSwitch, RemoteController
from mininet.topo import Topo


class DataCenterLeafSpineTopo(Topo):
    def build(self):
        sp1 = self.addSwitch("sp1", dpid="0000000000000011", protocols="OpenFlow13")
        sp2 = self.addSwitch("sp2", dpid="0000000000000012", protocols="OpenFlow13")
        edge1 = self.addSwitch("edge1", dpid="0000000000000014", protocols="OpenFlow13")

        leafs = [
            self.addSwitch(f"s{i}", dpid=f"000000000000000{i}", protocols="OpenFlow13")
            for i in range(1, 5)
        ]

        for leaf in leafs:
            self.addLink(sp1, leaf, cls=TCLink, bw=100, delay="0.5ms")
            self.addLink(sp2, leaf, cls=TCLink, bw=100, delay="0.5ms")

        self.addLink(edge1, sp1, cls=TCLink, bw=100, delay="1ms")
        self.addLink(edge1, sp2, cls=TCLink, bw=100, delay="1ms")

        scrubber = self.addHost("scrubber1", ip="10.0.99.10/16", mac="00:00:00:00:99:10")
        self.addLink(edge1, scrubber, cls=TCLink, bw=100, delay="0.5ms")

        host_idx = 1
        for leaf_idx, leaf in enumerate(leafs, start=1):
            for _ in range(2):
                h = self.addHost(
                    f"h{host_idx}",
                    ip=f"10.0.{leaf_idx}.{host_idx}/16",
                    mac=f"00:00:00:00:0{leaf_idx}:0{host_idx}",
                )
                self.addLink(leaf, h, cls=TCLink, bw=50, delay="0.2ms")
                host_idx += 1


def run():
    setLogLevel("info")
    topo = DataCenterLeafSpineTopo()
    net = Mininet(
        topo=topo,
        switch=OVSSwitch,
        controller=lambda name: RemoteController(name, ip="127.0.0.1", port=6653),
        link=TCLink,
        autoSetMacs=False,
    )
    net.start()
    print("\n=== Leaf-Spine 8-Rack Mininet Ready ===")
    print("Normal baseline test:   h4 iperf3 -s & ; h1 iperf3 -c 10.0.2.4 -t 30")
    print("DDoS SYN flood test:    edge1/h1 -> h3 (10.0.2.3): hping3 -S -p 80 --flood 10.0.2.3")
    print("East-West scan test:    h3 ping/nmap 10.0.3.5 (verify h4 unaffected after isolation)")
    CLI(net)
    net.stop()


if __name__ == "__main__":
    run()
