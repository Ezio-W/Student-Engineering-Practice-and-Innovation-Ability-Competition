"""Build the team handoff document (docs/团队协作交付文档.docx).

Content is derived from the actual Day-1 implementation:
  backend/app/protocol.py, topo.py, engine/sim.py, tests/ws_smoke.py
Run:  python tools/build_handoff_docx.py
"""
from __future__ import annotations

import os

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "docs", "团队协作交付文档.docx")

BODY_FONT = "微软雅黑"
MONO_FONT = "Consolas"
INK = RGBColor(0x1F, 0x25, 0x2B)
MUTED = RGBColor(0x60, 0x6C, 0x78)
ACCENT = RGBColor(0x1B, 0x4F, 0x72)
WARN = RGBColor(0xA6, 0x32, 0x2A)


# --------------------------------------------------------------------------- #
# low-level helpers
# --------------------------------------------------------------------------- #
def set_run_font(run, name=BODY_FONT, size=None, bold=None, color=None, mono=False):
    font = run.font
    font.name = MONO_FONT if mono else name
    if size:
        font.size = Pt(size)
    if bold is not None:
        font.bold = bold
    if color is not None:
        font.color.rgb = color
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = OxmlElement("w:rFonts")
        rpr.append(rfonts)
    ea = MONO_FONT if mono else name
    for attr in ("w:ascii", "w:hAnsi", "w:eastAsia", "w:cs"):
        rfonts.set(qn(attr), ea)


def shade(element, hex_fill: str):
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:color"), "auto")
    shd.set(qn("w:fill"), hex_fill)
    element.append(shd)


def cell_bg(cell, hex_fill: str):
    shade(cell._tc.get_or_add_tcPr(), hex_fill)


def para_shading(paragraph, hex_fill: str):
    shade(paragraph._p.get_or_add_pPr(), hex_fill)


def code_block(doc, text: str):
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(8)
    p.paragraph_format.left_indent = Cm(0.4)
    p.paragraph_format.line_spacing = 1.05
    para_shading(p, "F2F4F7")
    lines = text.split("\n")
    for i, line in enumerate(lines):
        run = p.add_run(line)
        set_run_font(run, size=8.5, mono=True, color=RGBColor(0x22, 0x2B, 0x35))
        if i < len(lines) - 1:
            run.add_break()
    return p


def body(doc, text: str, size=10.5, bold=False, color=INK, space_after=6, italic=False):
    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.3
    run = p.add_run(text)
    set_run_font(run, size=size, bold=bold, color=color)
    run.italic = italic
    return p


def bullet(doc, text: str, size=10.5):
    p = doc.add_paragraph(style="List Bullet")
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.3
    run = p.add_run(text)
    set_run_font(run, size=size)
    return p


def heading(doc, text: str, level=1, new_page=False):
    p = doc.add_heading(level=level)
    p.paragraph_format.space_before = Pt(12 if level == 1 else 8)
    p.paragraph_format.space_after = Pt(6)
    if new_page:
        p.paragraph_format.page_break_before = True
    run = p.add_run(text)
    set_run_font(run, size=15 if level == 1 else 11.5, bold=True,
                 color=ACCENT if level == 1 else INK)
    return p


def table(doc, headers, rows, widths=None, font_size=9, header_fill="1B4F72"):
    t = doc.add_table(rows=1, cols=len(headers))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    t.autofit = False
    # 固定列宽：不锁 layout 的话 Word/LO 会按内容重新均分，长文本列会被压扁
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    t._tbl.tblPr.append(layout)

    hdr = t.rows[0].cells
    for i, h in enumerate(headers):
        cell_bg(hdr[i], header_fill)
        p = hdr[i].paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.paragraph_format.space_after = Pt(1)
        run = p.add_run(h)
        set_run_font(run, size=font_size, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF))

    # 跨页重复表头
    tr_pr = t.rows[0]._tr.get_or_add_trPr()
    th = OxmlElement("w:tblHeader")
    th.set(qn("w:val"), "true")
    tr_pr.append(th)

    for r_i, row in enumerate(rows):
        cells = t.add_row().cells
        tr_row = t.rows[-1]._tr.get_or_add_trPr()
        cant = OxmlElement("w:cantSplit")
        cant.set(qn("w:val"), "true")
        tr_row.append(cant)
        if r_i % 2 == 1:
            for c in cells:
                cell_bg(c, "F5F7F9")
        for i, val in enumerate(row):
            p = cells[i].paragraphs[0]
            p.paragraph_format.space_after = Pt(1)
            p.paragraph_format.line_spacing = 1.2
            run = p.add_run(str(val))
            set_run_font(run, size=font_size)

    if widths:
        for i, w in enumerate(widths):
            t.columns[i].width = Cm(w)
        for row in t.rows:
            for i, w in enumerate(widths):
                row.cells[i].width = Cm(w)

    doc.add_paragraph().paragraph_format.space_after = Pt(2)
    return t


def add_footer_page_number(section):
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = p.add_run("数字孪生 + SDN 东西向运维系统 · Day 1 交付文档 · 第 ")
    set_run_font(run, size=8, color=MUTED)
    fld = OxmlElement("w:fldSimple")
    fld.set(qn("w:instr"), "PAGE")
    p._p.append(fld)
    run2 = p.add_run(" 页")
    set_run_font(run2, size=8, color=MUTED)


def note_box(doc, title: str, text: str, fill="FDF3E7", border_color=WARN):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.2)
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(8)
    p.paragraph_format.line_spacing = 1.3
    para_shading(p, fill)
    r1 = p.add_run(f"{title}  ")
    set_run_font(r1, size=10, bold=True, color=border_color)
    r2 = p.add_run(text)
    set_run_font(r2, size=10, color=INK)


# --------------------------------------------------------------------------- #
# document
# --------------------------------------------------------------------------- #
def build():
    doc = Document()

    normal = doc.styles["Normal"]
    normal.font.name = BODY_FONT
    normal.font.size = Pt(10.5)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)

    section = doc.sections[0]
    section.top_margin = Cm(2.0)
    section.bottom_margin = Cm(1.8)
    section.left_margin = Cm(2.2)
    section.right_margin = Cm(2.2)
    add_footer_page_number(section)

    # ---------------- 封面区 ----------------
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(36)
    p.paragraph_format.space_after = Pt(4)
    r = p.add_run("团队协作交付文档")
    set_run_font(r, size=26, bold=True, color=INK)

    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(2)
    r = p.add_run("数字孪生与 SDN 驱动的数据中心东西向网络安全及弹性运维系统")
    set_run_font(r, size=13, color=ACCENT)

    p = doc.add_paragraph()
    p.paragraph_format.space_after = Pt(18)
    r = p.add_run("Day 1「协议冻结 + 后端跑通」交接版 · v1.0 · 2026-12-12")
    set_run_font(r, size=10, color=MUTED)

    table(doc, ["项目", "内容"], [
        ["赛项", "2027 第十届中国大学生工程实践与创新能力大赛（工程场景数字化赛项）· 第二次校赛"],
        ["比赛时间", "暂定 2026-12-19（汇报 + 体验 ≤ 6 分钟，问答 ≤ 3 分钟）"],
        ["当前进度", "Day 1 完成并自测通过（24 项断言全绿）；Day 2 起 7 天冲刺"],
        ["文档读者", "A 线 3D 前端 / B 线 iPad 联调 / C 线 Mininet-SDN / D 线后端文档答辩"],
        ["代码位置", "E:\\工创大赛\\digital-twin"],
        ["一句话现状", "后端与协议已真跑通，前端只要照协议接，不必等任何人"],
    ], widths=[2.6, 13.4], font_size=9)

    note_box(doc, "先读这一条：",
             "协议已经冻结（dcn-twin/1.0）。任何一个字段的改动必须同时改 protocol.py、protocol.md 和前端，"
             "否则四天后的双引擎切换会全盘返工。这条是纪律，不是建议。")

    # ---------------- 0 十分钟上手 ----------------
    heading(doc, "0  十分钟上手")
    body(doc, "拿到这份文档后，按顺序做三件事，10 分钟内你就能在本地看到真实数据在跳。")

    table(doc, ["步骤", "操作", "预期结果"], [
        ["1", "双击 E:\\工创大赛\\digital-twin\\start.cmd",
         "控制台打印 python / port / 两个网址，服务起在 8000"],
        ["2", "浏览器打开 http://127.0.0.1:8000/twin",
         "深色大屏：6 个 KPI、8 个 42U 机柜、链路表、OpenFlow 流表"],
        ["3", "浏览器打开 http://127.0.0.1:8000/pad，点「注入 DDoS 洪泛」",
         "大屏 0.2 秒内丢包飙到 80%+，告警定位到 Rack-A2 / 18U / s2-eth3"],
    ], widths=[1.2, 7.4, 7.4])

    body(doc, "注意：这台机器 PowerShell 执行策略是 Restricted，直接跑 .\\run.ps1 会被拒绝，"
              "所以入口是 start.cmd。想用 ps1：powershell -ExecutionPolicy Bypass -File .\\run.ps1。",
         size=10, color=MUTED)

    # ---------------- 1 全景 ----------------
    heading(doc, "1  系统全景：现在有什么、没有什么")

    heading(doc, "1.1  架构（标注已实现部分）", level=2)
    code_block(doc, """大屏 /twin（React+Three.js，Day2 起替换）      iPad /pad（响应式 Web，已可用）
                 \\                                    /
                  ---------- 局域网 WebSocket (5Hz) ----
                                    |
                 Python FastAPI 统一网关  backend/app/main.py       已实现
                 状态聚合 / 场景编排 / 指令下发 / 静态托管
                                    |
                    NetworkEngine 统一接口（热切换）
                    /                            \\
      主引擎 sim（纯 Python 仿真）        备引擎 mininet（Day5-6 接入）
      engine/sim.py  已实现               engine/base.py 接口已冻结""")

    heading(doc, "1.2  已实现 / 未实现（对外必须这么讲）", level=2)
    table(doc, ["能力", "状态", "说明"], [
        ["WebSocket 协议 + 5Hz 推送", "已跑通", "7 类报文，见 protocol.md"],
        ["2 Spine + 4 Leaf + 8 Host + Scrubber + Border", "已跑通", "16 节点 / 20 链路，与 Day5 Mininet 同一份数据"],
        ["P0 场景一：DDoS 洪泛 → 限速 / 清洗牵引", "已跑通", "丢包 82.3% → 25.0%（Meter 2G）→ 0.0%（清洗）"],
        ["P0 场景二：横向扫描 → U 位定位 → 微隔离", "已跑通", "告警带 rack/u/port，DROP 流表下发"],
        ["P1 场景三：Spine-1 故障 → 动态重路由", "仿真可演示", "RTT 6.16ms → 1.96ms，待 Day6 用真引擎复现"],
        ["机柜功耗 / 温升 / PUE 联动", "仿真可演示", "稳态经验公式，非热力学仿真"],
        ["3D 三维机房", "Day 2–3", "当前 /twin 只有数值与 U 位条"],
        ["真实 Mininet + OvS + OpenFlow 流表", "Day 5–6", "协议已预留 set_engine 开关"],
        ["权限 / 登录 / 数据库", "不做", "手册明确砍掉，开局直接进主画面"],
    ], widths=[8.0, 2.6, 5.4])

    # ---------------- 2 协议速查 ----------------
    heading(doc, "2  协议速查（前端只读这一节就够）")
    body(doc, "完整字段表在 protocol.md，这里给的是「怎么用」。")

    heading(doc, "2.1  三条规矩", level=2)
    bullet(doc, "连 ws://<host>:8000/ws，第一帧一定是 hello（含整份静态拓扑），第二帧 state，第三帧 flows。")
    bullet(doc, "hello.topology 只在连接时读一次并缓存；state 只给动态数值，不要重复请求静态资产。")
    bullet(doc, "指令是幂等的：重复下发只会刷新状态，不会叠加流量。收尾一律发 reset。")

    heading(doc, "2.2  报文一览", level=2)
    table(doc, ["type", "方向", "频率", "用途"], [
        ["hello", "S→C", "连接时一次", "协议版本、引擎、tick 频率、完整拓扑（机柜/U 位/IP/端口/链路）"],
        ["state", "S→C", "5 Hz", "全量动态快照：fabric、policies、attack、scan、racks、nodes、links、alerts"],
        ["flows", "S→C", "5 Hz", "OpenFlow 1.3 table 0 流表（含 packet_count），字段名对齐 ovs-ofctl"],
        ["alert", "S→C", "事件驱动", "告警产生/清除；scope 即物理定位载荷"],
        ["ack", "S→C", "1:1", "指令执行成功回执，detail 带生效细节"],
        ["error", "S→C", "1:1", "bad_envelope / bad_param / unknown_action / engine_unavailable"],
        ["command", "C→S", "按需", "9 个动作，见 2.5"],
    ], widths=[2.0, 1.6, 2.4, 10.0])

    heading(doc, "2.3  state 里前端最常用的字段", level=2)
    table(doc, ["字段", "类型", "含义 / 怎么用"], [
        ["nodes[].id", "string", "唯一标识：spine1/2、leaf1-4、host1-8、scrubber、border"],
        ["nodes[].rack / .u", "string / int", "物理位置，3D 与 U 位图直接按它摆位"],
        ["nodes[].status", "enum", "normal / attacked / congested / isolated / down → 决定颜色"],
        ["nodes[].rx_gbps / .drop_pct / .rtt_ms", "float", "单节点指标，HUD 直接显示"],
        ["links[].state", "enum", "up / high / congested / cleaning / down → 桥架色阶"],
        ["links[].util_pct", "float", "0–100，绿 <60、黄 60–85、红 ≥85、紫=清洗"],
        ["racks[].power_kw / .temp_in_c / .temp_out_c / .pue", "float", "机柜级热指标，做顶部浮标"],
        ["fabric.*", "object", "全网吞吐/时延/丢包/流表数/断链数/在线端数"],
        ["alerts[]", "array", "当前激活告警全量（晚加入客户端靠它补齐，见 2.4）"],
    ], widths=[6.2, 2.4, 7.4])

    heading(doc, "2.4  三个容易踩的点", level=2)
    note_box(doc, "告警要双通道用：",
             "alert 帧只是「变化事件」。中途连上的客户端（评委拿 iPad 那一刻才连）拿不到之前的告警，"
             "所以每次 state 都带 alerts 全量快照：state 里消失的 id 就当作「已恢复」，把那条置灰划掉即可。",
             fill="EAF2F8", border_color=ACCENT)
    note_box(doc, "单位不要自己换算：",
             "所有数值字段后缀就是单位（_gbps / _ms / _pct / _kw / _c / _s），只做显示格式化，不要 ×1000 或 ÷8。"
             "评委会问「这个 82.5% 怎么来的」，答错单位就露馅。",
             fill="EAF2F8", border_color=ACCENT)
    note_box(doc, "颜色语义固定：",
             "绿=正常、黄=高负载、红=拥塞/攻击、紫=清洗牵引、灰=断链。前端不要自创配色，"
             "这是评委一眼能读懂的 DCIM 工业语义。",
             fill="EAF2F8", border_color=ACCENT)

    heading(doc, "2.5  指令表（iPad 端全部动作）", level=2)
    table(doc, ["action", "params", "效果"], [
        ["inject_ddos", "target_rack(A2), intensity_gbps(0.1–100)", "锁定 host3，端口 s2-eth3"],
        ["inject_scan", "src_host(host3)", "向其余 7 台 host 发 48 kpps 探测"],
        ["inject_link_failure", "link(spine1)", "断开 6 条 spine1 相关链路"],
        ["set_meter_rate", "rate_gbps(0.1–10) 或 null", "下发/撤销 meter 流表"],
        ["mitigate_scrub", "enabled(bool)", "牵引至 Rack-B3 清洗，残差 3%"],
        ["micro_isolate", "enabled(bool)", "s2-eth3 下发 DROP"],
        ["enable_reroute", "enabled(bool)", "ECMP 切至 spine2"],
        ["set_engine", "engine(sim/mininet)", "Day6 热切换；现在传 mininet 返回 engine_unavailable"],
        ["reset", "—", "清空全部工况与告警"],
    ], widths=[4.0, 6.6, 5.4])

    heading(doc, "2.6  最小可用客户端（直接抄）", level=2)
    code_block(doc, """const ws = new WebSocket(`ws://${location.host}/ws`);
ws.onmessage = (ev) => {
  const { type, data } = JSON.parse(ev.data);
  if (type === 'hello')  cacheTopology(data.topology);   // 只读一次
  if (type === 'state')  renderFrame(data);              // 5 Hz 主循环
  if (type === 'flows')  renderFlowTable(data.flows);
  if (type === 'alert')  flashAlert(data);               // 变化事件
};
function send(action, params = {}) {
  ws.send(JSON.stringify({ type: 'command', v: 1, ts: Date.now(), seq: ++n,
                           data: { action, params } }));
}
send('inject_ddos', { target_rack: 'A2', intensity_gbps: 8 });""")
    body(doc, "现成的实现见 web/shared/client.js（含断线自动重连，可直接被 3D 页面复用）。", size=10, color=MUTED)

    # ---------------- 3 分工 ----------------
    heading(doc, "3  四条战线的分工与下一步", new_page=True)

    table(doc, ["线", "你负责", "从 Day 2 开始做什么", "验收标准"], [
        ["A  3D 大屏", "web/twin/（Day2 起新建 twin3d）",
         "读 hello.topology 程序化生成 8 机柜（42U、冷热通道、静电地板、顶部桥架）；"
         "按 nodes[].status 上色、links[].util_pct 做桥架色阶光带；工业级打光，去游戏化",
         "核显笔记本稳定 60fps；拔掉外网仍能满血渲染；改 state 数值画面同步变化"],
        ["B  iPad 联调", "web/pad/",
         "现有 /pad 已可交评委，做视觉打磨 + 断线重连验收 + 锁屏唤醒；"
         "把处置成效对比卡做成策略生效自动弹出",
         "iPad Safari 全屏操作，大屏同步延迟 <100ms；锁屏唤醒后 WebSocket 自动重连"],
        ["C  Mininet", "backend/app/engine/mininet_engine.py（新建）",
         "按 backend/app/topo.py 的节点 id / 端口 s2-eth3 / IP 10.0.2.3 搭 2S+4L+8H+1Scrubber；"
         "写 ovs-ofctl 限速/微隔离/重路由，实现 NetworkEngine 六个方法",
         "iperf3/hping3 跑出真实吞吐/丢包/时延；与 sim 一键切换，前端不报错不闪烁"],
        ["D  后端/答辩", "backend/app/、docs/",
         "扩场景、补实测数据接口、写 PPT 与 6+3 分钟讲稿；组织断网彩排",
         "PPT 含工程原理图、实测对比表、半成品边界与 V1→V2→V3 迭代路线"],
    ], widths=[2.4, 3.4, 6.4, 5.2], font_size=8.5)

    heading(doc, "3.1  给 A 线（3D）的硬约束", level=2)
    bullet(doc, "不要手搓 Blender 模型、不要 .glb 外部资产、不要 UE5、不要 VR。全部 Three.js 程序化几何体 + CanvasTexture。")
    bullet(doc, "机柜尺寸按 42U 真实比例，U 位编号必须在界面上可读（评委要找「A 排 2 号柜第 18U」）。")
    bullet(doc, "颜色只允许用 2.4 的色板语义，禁止霓虹、粒子爆炸、血条、机柜自动开门。")
    bullet(doc, "物理视图 ↔ 逻辑拓扑透视切换是评分点（表现力 10%），Day 3 必须做出来。")

    heading(doc, "3.2  给 B 线（iPad）的硬约束", level=2)
    bullet(doc, "单屏不滚动，按钮最小 48px 高，三区结构：注入区 / 策略区 / 成效区。")
    bullet(doc, "iPad 上没有悬停，所有信息在点击后 0.2 秒内以 toast 或卡片反馈。")
    bullet(doc, "断网态要有明确提示，不允许白屏；client.js 已做指数退避重连，直接用。")

    heading(doc, "3.3  给 C 线（Mininet）的硬约束", level=2)
    bullet(doc, "节点 id、端口名、IP 必须与 topo.py 逐字一致（host3 = s2-eth3 = 10.0.2.3），否则双引擎切换会对不上。")
    bullet(doc, "热切换只换 NetworkEngine 实现，网关、协议、前端一行不改。")
    bullet(doc, "实测数据要留证：吞吐、丢包、时延、恢复耗时，截图 + 表格，Day 6 给 D 线做 PPT。")

    heading(doc, "3.4  给 D 线（文档答辩）的口径", level=2)
    table(doc, ["指标", "我们怎么算的（照背）"], [
        ["丢包率", "业务实例服务能力 1.5 Gbps，超出部分尾丢弃：loss = max(0, offered−1.5)/offered"],
        ["Meter 限速", "allowed = min(offered, rate)，其余在交换机侧被 meter 丢弃（OpenFlow Meter / RFC 7014）"],
        ["清洗牵引", "97% 洪泛被牵引至 Rack-B3 过滤，残留 3% 进入业务"],
        ["时延", "1.25 + 0.2×负载 + 0.55×残余攻击 + 故障惩罚（排队线性近似）"],
        ["温升 / PUE", "P=1.15+0.06×Gb/s；T_in=24+0.8(P−1.6)；T_out=T_in+8.5+1.1(P−1.2)；PUE=1.24+0.01(T_out−31.5)"],
    ], widths=[3.0, 13.0])
    body(doc, "必须主动说明：这是可解释的工程近似，真实数据由 Day5–6 的 Mininet 实测补齐。"
              "手册 Q1/Q4 明确要求「坦诚说明半成品范围」，不许吹成抓包实测。", size=10, color=WARN)

    # ---------------- 4 约定 ----------------
    heading(doc, "4  工程约定（谁都不能破）")
    table(doc, ["约定", "原因"], [
        ["不擅自改协议字段", "改了要三方同步，等于把 Day4–6 的联调时间烧掉"],
        ["零外网资源：不用 CDN、不用在线字体、不用外链图标", "赛场只给手机热点，手册第 5 节第 7 条"],
        ["节点 id / 端口 / IP 只在 topo.py 定义一次", "Day5 Mininet 复用同一份，避免两套命名"],
        ["颜色语义固定：绿正常 / 黄高负载 / 红拥塞 / 紫清洗 / 灰断链", "工业 DCIM 语义，评委一眼能懂"],
        ["新依赖必须进 _vendor（vendored），不 pip install", "现场断网、评审电脑无环境"],
        ["所有页面必须能 localhost + 局域网 IP 双通道访问", "大屏本机开，iPad 走热点"],
    ], widths=[7.2, 8.8])

    body(doc, "不要动的文件：backend/app/protocol.py、topo.py、engine/base.py —— 这三个是契约，改动前先在群里说。",
         bold=True, color=WARN, size=10)

    # ---------------- 5 运行 ----------------
    heading(doc, "5  运行、联调与排错")

    heading(doc, "5.1  启动", level=2)
    code_block(doc, """cd E:\\工创大赛\\digital-twin
start.cmd            默认 8000
start.cmd 8010       换端口（8000 被占时）

# 想用 PowerShell 版（本机策略是 Restricted，必须带 Bypass）
powershell -ExecutionPolicy Bypass -File .\\run.ps1 -Port 8000""")

    heading(doc, "5.2  iPad 现场接入（手册要求的验收动作）", level=2)
    code_block(doc, """# 1. 笔记本与 iPad 连同一个手机热点
# 2. 查热点网卡地址
ipconfig
# 3. 一次性放行入站（管理员 PowerShell，只需一次）
New-NetFirewallRule -DisplayName "DCN Twin 8000" -Direction Inbound `
  -Protocol TCP -LocalPort 8000 -Action Allow -Profile Private
# 4. iPad Safari 打开
http://<笔记本IP>:8000/pad      # 加到主屏幕可全屏
http://<笔记本IP>:8000/twin     # 大屏那台笔记本本地打开""")

    heading(doc, "5.3  自测", level=2)
    code_block(doc, """# 服务已启动的前提下，24 项断言（现场改完代码跑一遍再演示）
$env:PYTHONPATH = "E:\\工创大赛\\digital-twin\\_vendor"
python tests\\ws_smoke.py

# 页面静态检查（不依赖浏览器：DOM id 引用 + 零外网资源）
node tools\\check_pages.js""")

    heading(doc, "5.4  排错表", level=2)
    table(doc, ["现象", "原因", "处理"], [
        [".\\run.ps1 报 PSSecurityException", "PowerShell 执行策略 Restricted", "改用 start.cmd，或加 -ExecutionPolicy Bypass"],
        ["pip install 报 PermissionError", "沙箱/权限限制写临时目录", "不要 pip，依赖已在 _vendor，直接 start.cmd"],
        ["页面打不开但本机能开", "防火墙未放行 8000", "执行 5.2 第 3 步"],
        ["iPad 能开但数据不动", "不在同一网段 / 热点开了 AP 隔离", "关 AP 隔离，确认 ipconfig 与 iPad 同网段"],
        ["端口 8000 被占", "上一个进程没退干净", "start.cmd 8010，或 taskkill 对应 python"],
        ["数据看着像假的 / 不动", "页面开了但 WS 断开", "看右上角圆点：绿色=已连接，红色=自动重连中"],
    ], widths=[5.4, 5.0, 5.6])

    # ---------------- 6 排期 ----------------
    heading(doc, "6  8 天排期对照", new_page=True)
    table(doc, ["日期", "目标", "状态"], [
        ["12/11 Day1", "协议冻结 + FastAPI + 仿真器上线，iPad 经热点收到推送", "已完成，24 项断言全绿"],
        ["12/12 Day2", "3D 机房基础场景：8 机柜冷热通道、静电地板、顶部桥架、运镜与工业打光", "A 线主攻"],
        ["12/13 Day3", "DCIM 面板：CanvasTexture 机柜面板、物理↔拓扑透视、42U U 位图 + 流表抽屉、ECharts 曲线", "A 线"],
        ["12/14 Day4", "/pad 上线，P0 场景一/二在仿真引擎下完整双端联动（有余力接场景三）", "B 线"],
        ["12/15 Day5", "VM 内 2S+4L+8H+1Scrubber 跑通，iperf3 正常流 + hping3 攻击流 + 流表限速/微隔离", "C 线"],
        ["12/16 Day6", "FastAPI 接入 Mininet 采集，主备引擎热切换验证，记录实测数据并截图", "C+D 线"],
        ["12/17 Day7", "答辩 PPT（原理图/实测对比/半成品边界/迭代路线）+ 6+3 分钟讲稿 + 前端断线重连加固", "D 线"],
        ["12/18 Day8", "全真断网彩排 ≥5 遍，含主引擎切备引擎应急演练，检查电量与转接线", "全员"],
        ["12/19", "第二次校赛（汇报 + 体验 ≤6 分钟，问答 ≤3 分钟）", "比赛日"],
    ], widths=[2.6, 10.2, 3.2])

    note_box(doc, "进度提醒：",
             "手册排的是 12/11 = Day1，实际今天已是 12/12，等于已经消耗掉一天缓冲。"
             "Day2 的 Three.js 是 8 天里最重的一块，建议今晚就把协议对齐做完，明天不要返工。")

    # ---------------- 7 答辩 ----------------
    heading(doc, "7  高频追问的标准答案（全员背）")
    table(doc, ["评委可能问", "一句话答案"], [
        ["是写死的动画还是真在跑网络？",
         "底层是 VM 里真实 Mininet + OvS + OS-Ken，指标来自 OpenFlow 流表与 iperf3 发包；"
         "同时有同协议的纯 Python 兜底引擎，现场可无缝切换。"],
        ["3D 只是为了好看？2D 拓扑不行吗？",
         "2D 只能说 10.0.2.3 异常，3D + 42U 立面能直接说「A 排 2 号柜 18U」，定位与处置在同一屏闭掉。"],
        ["没硬件怎么体现工程落地？",
         "网络工程的核心是控制面与数据面分离；我们用工业标准 Mininet+OpenFlow 验证控制逻辑，"
         "V2.0 把南向接口指向真实交换机与 ESP32 即可平滑升级。"],
        ["哪些跑通了、哪些还是半成品？",
         "P0 的拓扑仿真、DDoS 限流与清洗、横向扫描定位与端口级微隔离、双端实时联动已跑通并有实测数据；"
         "精细热力学仿真、真实硬件对接属半成品/规划。"],
        ["华为 CloudFabric、思科 ACI 已经很强，你们好在哪？",
         "不比转发性能。我们解决 SDN 逻辑与 DCIM 物理「两张皮」：U 位定位与 OpenFlow 微隔离在同一闭环；"
         "开放标准去厂商绑定、成本低；Mininet 提供变更前预演沙箱。"],
    ], widths=[5.2, 10.8])

    # ---------------- 8 文件清单 ----------------
    heading(doc, "8  文件清单：谁该看哪个")
    table(doc, ["文件", "作用", "谁必读"], [
        ["protocol.md", "协议唯一权威（字段、指令、指标口径）", "全员"],
        ["README.md", "启动、接入、目录结构、边界", "全员"],
        ["backend/app/topo.py", "拓扑真源（节点 id / 端口 / IP / U 位）", "A、C"],
        ["backend/app/protocol.py", "报文 Pydantic 模型", "A、B、C"],
        ["backend/app/engine/base.py", "NetworkEngine 六个方法（切换契约）", "C、D"],
        ["backend/app/engine/sim.py", "仿真模型与公式", "C、D"],
        ["backend/app/main.py", "网关：5Hz 广播、指令、静态托管", "D"],
        ["web/shared/client.js", "WS 客户端（含重连），3D 页可直接复用", "A、B"],
        ["tests/ws_smoke.py", "24 项验收断言", "全员（演示前跑）"],
        ["docs/screenshots/", "P0 前后对比截图，PPT 留证素材", "D"],
    ], widths=[5.4, 7.8, 2.8])

    # ---------------- 9 检查表 ----------------
    heading(doc, "9  交接确认清单")
    for item in [
        "我能在本地把服务跑起来，并看到两个页面（/twin 与 /pad）",
        "我点「注入 DDoS」后，大屏丢包率会在 0.2 秒内明显上升",
        "我清楚协议已冻结，改字段要先在群里同步三方",
        "我知道自己这条线 Day2–Day3 的具体交付物和验收标准",
        "我确认所有页面都不请求任何外网资源",
        "我跑过一次 tests/ws_smoke.py 并且全绿",
    ]:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.left_indent = Cm(0.3)
        r = p.add_run("□  ")
        set_run_font(r, size=11)
        r = p.add_run(item)
        set_run_font(r, size=10.5)

    body(doc, "有任何协议或接口上的疑问，先看 protocol.md 再问人；文档与实现对不上，以实现为准并当天反馈给 D 线修正文档。",
         size=10, color=MUTED)

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    doc.save(OUT)
    print("saved:", OUT)


if __name__ == "__main__":
    build()