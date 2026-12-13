"""Physical + logical topology: the single data source also used by the Mininet
script on Day 5.

Layout (fixed by the playbook -- do not grow it):
  front row  Rack-A1..A4 : 4 x (1 Leaf + 2 Host), 42U
  back row   Rack-B1..B2 : 2 x Spine (Leaf-Spine non-blocking fat-tree)
             Rack-B3     : Scrubber / 清洗机柜
             Rack-B4     : Border gateway / 出口路由

Addressing: host N in Rack-A<i> => 10.0.<i>.N, port on leaf<i> is eth<N>.
So the playbook's "Rack-A2 / 18U / s2-eth3 / 10.0.2.3" is exactly host3.
"""
from __future__ import annotations

LINK_CAPACITY_GBPS = 10.0          # 万兆接入 / 汇聚
FABRIC_OVERSUB = 1.0               # 2 Spine x 4 Leaf = 无阻塞

RACK_IDS = ["A1", "A2", "A3", "A4", "B1", "B2", "B3", "B4"]

# rack -> leaf switch
ACCESS = {
    "A1": {"leaf": "leaf1", "hosts": ["host1", "host2"]},
    "A2": {"leaf": "leaf2", "hosts": ["host3", "host4"]},
    "A3": {"leaf": "leaf3", "hosts": ["host5", "host6"]},
    "A4": {"leaf": "leaf4", "hosts": ["host7", "host8"]},
}

SPINES = ["spine1", "spine2"]

# node -> (rack, u) ; 42U cabinet, servers low, switch high
U_MAP = {
    "host1": ("A1", 18), "host2": ("A1", 30),
    "host3": ("A2", 18), "host4": ("A2", 30),
    "host5": ("A3", 18), "host6": ("A3", 30),
    "host7": ("A4", 18), "host8": ("A4", 30),
    "leaf1": ("A1", 42), "leaf2": ("A2", 42),
    "leaf3": ("A3", 42), "leaf4": ("A4", 42),
    "spine1": ("B1", 42), "spine2": ("B2", 42),
    "scrubber": ("B3", 42),
    "border": ("B4", 42),
}

NODE_KIND = {
    **{h: "host" for r in ACCESS.values() for h in r["hosts"]},
    **{r["leaf"]: "leaf" for r in ACCESS.values()},
    "spine1": "spine", "spine2": "spine",
    "scrubber": "scrubber", "border": "border",
}

NODE_IP = {
    "host1": "10.0.1.1", "host2": "10.0.1.2",
    "host3": "10.0.2.3", "host4": "10.0.2.4",
    "host5": "10.0.3.5", "host6": "10.0.3.6",
    "host7": "10.0.4.7", "host8": "10.0.4.8",
    "leaf1": "10.0.255.1", "leaf2": "10.0.255.2",
    "leaf3": "10.0.255.3", "leaf4": "10.0.255.4",
    "spine1": "10.0.254.1", "spine2": "10.0.254.2",
    "scrubber": "10.0.253.1", "border": "10.0.252.1",
}

# host -> (leaf, switch port). Port index == global host index so that the
# playbook's "Rack-A2 / 18U / s2-eth3" resolves to host3 on leaf2.
HOST_PORT = {}
for _i, (_rack, _r) in enumerate(ACCESS.items(), start=1):
    for _h in _r["hosts"]:
        HOST_PORT[_h] = (_r["leaf"], f"s{_i}-eth{int(_h[4:])}")

# physical links: (id, a, b, kind)
LINKS = []
for _i, (_rack, _r) in enumerate(ACCESS.items(), start=1):
    for _sp in SPINES:
        LINKS.append((f"{_r['leaf']}-{_sp}", _r["leaf"], _sp, "fabric"))
    for _h in _r["hosts"]:
        LINKS.append((f"{_h}-{_r['leaf']}", _h, _r["leaf"], "access"))
LINKS.append(("border-spine1", "border", "spine1", "north"))
LINKS.append(("border-spine2", "border", "spine2", "north"))
LINKS.append(("spine1-scrubber", "spine1", "scrubber", "scrub"))
LINKS.append(("spine2-scrubber", "spine2", "scrubber", "scrub"))

LINK_KIND = {lid: kind for lid, _a, _b, kind in LINKS}

# the one link the playbook breaks: "切断 Spine-1 核心链路"
SPINE1_LINKS = [lid for lid, a, b, _k in LINKS if "spine1" in (a, b)]

TOTAL_HOSTS = 8
TOTAL_U = 42


def topology_doc() -> dict:
    """Wire payload for `hello.topology` -- front-end renders straight from this."""
    racks = []
    for rid in RACK_IDS:
        if rid in ACCESS:
            racks.append({
                "id": rid, "role": "access", "u_total": TOTAL_U,
                "leaf": ACCESS[rid]["leaf"], "hosts": ACCESS[rid]["hosts"],
            })
        else:
            role = {"B1": "spine", "B2": "spine", "B3": "scrubber", "B4": "border"}[rid]
            racks.append({"id": rid, "role": role, "u_total": TOTAL_U,
                          "leaf": None, "hosts": []})
    nodes = []
    for nid, (rack, u) in U_MAP.items():
        nodes.append({
            "id": nid, "kind": NODE_KIND[nid], "rack": rack, "u": u,
            "ip": NODE_IP[nid],
            "port": HOST_PORT[nid][1] if nid in HOST_PORT else None,
        })
    links = [{"id": lid, "a": a, "b": b, "kind": k,
              "capacity_gbps": LINK_CAPACITY_GBPS} for lid, a, b, k in LINKS]
    return {"racks": racks, "nodes": nodes, "links": links,
            "capacity_gbps": LINK_CAPACITY_GBPS}