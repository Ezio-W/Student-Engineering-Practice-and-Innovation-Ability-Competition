"""OS-Ken / Ryu OpenFlow 1.3 SDN Controller with REST Control API.

Launch inside Ubuntu VM:
    osken-manager sdn_controller.py --ofp-tcp-listen-port 6653 --wsapi-port 8080
"""

from __future__ import annotations

import json
from typing import Any

try:
    from os_ken.app.wsgi import ControllerBase, WSGIApplication, Response, route
    from os_ken.base import app_manager
    from os_ken.controller import ofp_event
    from os_ken.controller.handler import CONFIG_DISPATCHER, MAIN_DISPATCHER, set_ev_cls
    from os_ken.ofproto import ofproto_v1_3
    from os_ken.lib.packet import ethernet, packet
except ImportError:  # Fallback to Ryu if OS-Ken is not installed
    from ryu.app.wsgi import ControllerBase, WSGIApplication, Response, route  # type: ignore
    from ryu.base import app_manager  # type: ignore
    from ryu.controller import ofp_event  # type: ignore
    from ryu.controller.handler import CONFIG_DISPATCHER, MAIN_DISPATCHER, set_ev_cls  # type: ignore
    from ryu.ofproto import ofproto_v1_3  # type: ignore
    from ryu.lib.packet import ethernet, packet  # type: ignore


APP_INSTANCE_NAME = "dcim_sdn_app"
DPID_NAME_MAP = {
    0x1: "s1",
    0x2: "s2",
    0x3: "s3",
    0x4: "s4",
    0x11: "sp1",
    0x12: "sp2",
    0x14: "edge1",
}


class DcimSdnController(app_manager.OSKenApp if hasattr(app_manager, "OSKenApp") else app_manager.RyuApp):
    OFP_VERSIONS = [ofproto_v1_3.OFP_VERSION]
    _CONTEXTS = {"wsgi": WSGIApplication}

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.mac_to_port: dict[int, dict[str, int]] = {}
        self.datapaths: dict[int, Any] = {}
        self.installed_policies: list[dict[str, Any]] = []
        wsgi = kwargs["wsgi"]
        wsgi.register(SdnRestApi, {APP_INSTANCE_NAME: self})

    @set_ev_cls(ofp_event.EventOFPSwitchFeatures, CONFIG_DISPATCHER)
    def switch_features_handler(self, ev: Any) -> None:
        datapath = ev.msg.datapath
        ofproto = datapath.ofproto
        parser = datapath.ofproto_parser
        self.datapaths[datapath.id] = datapath

        match = parser.OFPMatch()
        actions = [parser.OFPActionOutput(ofproto.OFPP_CONTROLLER, ofproto.OFPCML_NO_BUFFER)]
        self.add_flow(datapath, 0, match, actions)

    def add_flow(self, datapath: Any, priority: int, match: Any, actions: list[Any], meter_id: int | None = None) -> None:
        ofproto = datapath.ofproto
        parser = datapath.ofproto_parser
        inst = [parser.OFPInstructionActions(ofproto.OFPIT_APPLY_ACTIONS, actions)]
        if meter_id is not None:
            inst.insert(0, parser.OFPInstructionMeter(meter_id))
        mod = parser.OFPFlowMod(
            datapath=datapath,
            priority=priority,
            match=match,
            instructions=inst,
        )
        datapath.send_msg(mod)

    @set_ev_cls(ofp_event.EventOFPPacketIn, MAIN_DISPATCHER)
    def _packet_in_handler(self, ev: Any) -> None:
        msg = ev.msg
        datapath = msg.datapath
        ofproto = datapath.ofproto
        parser = datapath.ofproto_parser
        in_port = msg.match["in_port"]

        pkt = packet.Packet(msg.data)
        eth = pkt.get_protocols(ethernet.ethernet)[0]
        dpid = datapath.id
        self.mac_to_port.setdefault(dpid, {})
        self.mac_to_port[dpid][eth.src] = in_port

        out_port = self.mac_to_port[dpid].get(eth.dst, ofproto.OFPP_FLOOD)
        actions = [parser.OFPActionOutput(out_port)]
        if out_port != ofproto.OFPP_FLOOD:
            match = parser.OFPMatch(in_port=in_port, eth_dst=eth.dst, eth_src=eth.src)
            self.add_flow(datapath, 10, match, actions)

        data = msg.data if msg.buffer_id == ofproto.OFP_NO_BUFFER else None
        out = parser.OFPPacketOut(
            datapath=datapath,
            buffer_id=msg.buffer_id,
            in_port=in_port,
            actions=actions,
            data=data,
        )
        datapath.send_msg(out)

    def apply_micro_segmentation(self, enabled: bool) -> None:
        s2 = self.datapaths.get(0x2)
        if not s2:
            return
        parser = s2.ofproto_parser
        ofproto = s2.ofproto
        match = parser.OFPMatch(in_port=3, eth_type=0x0800, ipv4_src="10.0.2.3")
        if enabled:
            self.add_flow(s2, 100, match, [])
            self._upsert_policy("s2", 100, "in_port=3, ipv4_src=10.0.2.3", "DROP", "Micro-segmentation")
        else:
            mod = parser.OFPFlowMod(
                datapath=s2,
                command=ofproto.OFPFC_DELETE,
                out_port=ofproto.OFPP_ANY,
                out_group=ofproto.OFPG_ANY,
                priority=100,
                match=match,
            )
            s2.send_msg(mod)
            self.installed_policies = [p for p in self.installed_policies if p["priority"] != 100]

    def apply_divert_scrubber(self, enabled: bool) -> None:
        edge1 = self.datapaths.get(0x14)
        if not edge1:
            return
        parser = edge1.ofproto_parser
        ofproto = edge1.ofproto
        match = parser.OFPMatch(eth_type=0x0800, ipv4_dst="10.0.2.3")
        if enabled:
            self.add_flow(edge1, 200, match, [parser.OFPActionOutput(3)])
            self._upsert_policy("edge1", 200, "ipv4_dst=10.0.2.3", "OUTPUT:scrubber1", "DDoS diverted")
        else:
            mod = parser.OFPFlowMod(
                datapath=edge1,
                command=ofproto.OFPFC_DELETE,
                out_port=ofproto.OFPP_ANY,
                out_group=ofproto.OFPG_ANY,
                priority=200,
                match=match,
            )
            edge1.send_msg(mod)
            self.installed_policies = [p for p in self.installed_policies if p["priority"] != 200]

    def _upsert_policy(self, switch_id: str, priority: int, match: str, actions: str, note: str) -> None:
        self.installed_policies = [p for p in self.installed_policies if p["priority"] != priority]
        self.installed_policies.insert(
            0,
            {
                "switch_id": switch_id,
                "table_id": 0,
                "priority": priority,
                "match": match,
                "actions": actions,
                "packet_count": 0,
                "byte_count": 0,
                "status": "mitigation",
                "note": note,
            },
        )


class SdnRestApi(ControllerBase):
    def __init__(self, req: Any, link: Any, data: dict[str, Any], **config: Any) -> None:
        super().__init__(req, link, data, **config)
        self.app: DcimSdnController = data[APP_INSTANCE_NAME]

    @route("sdn", "/sdn/flows", methods=["GET"])
    def get_flows(self, req: Any, **kwargs: Any) -> Response:
        return Response(content_type="application/json", body=json.dumps({"rules": self.app.installed_policies}))

    @route("sdn", "/sdn/policy/micro_segment", methods=["POST"])
    def micro_segment(self, req: Any, **kwargs: Any) -> Response:
        body = json.loads(req.body or b"{}")
        self.app.apply_micro_segmentation(bool(body.get("enabled", True)))
        return Response(content_type="application/json", body=json.dumps({"ok": True}))

    @route("sdn", "/sdn/policy/divert_scrubber", methods=["POST"])
    def divert_scrubber(self, req: Any, **kwargs: Any) -> Response:
        body = json.loads(req.body or b"{}")
        self.app.apply_divert_scrubber(bool(body.get("enabled", True)))
        return Response(content_type="application/json", body=json.dumps({"ok": True}))

    @route("sdn", "/sdn/reset", methods=["POST"])
    def reset(self, req: Any, **kwargs: Any) -> Response:
        self.app.apply_micro_segmentation(False)
        self.app.apply_divert_scrubber(False)
        return Response(content_type="application/json", body=json.dumps({"ok": True}))
