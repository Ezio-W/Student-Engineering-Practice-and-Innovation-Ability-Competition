#!/usr/bin/env python3
"""Update both PPTX decks in place to the finalized 10 Main + 2 Backup Appendix
structure (12 slides total), aligned 100% with the finalized docs, 10 Hz
5-arm ablation, Online Calibration, Anti-PingPong, and 5-dimension tech stack.

Targets:
  - 校赛答辩PPT.pptx
  - output/校赛答辩PPT-投影版.pptx
"""
from __future__ import annotations

from pathlib import Path
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT_DIR = Path(__file__).resolve().parents[2]


def trim_slides(prs: Presentation, keep: int = 10) -> None:
    """Ensure idempotency by removing any slides beyond index `keep`."""
    sldIdLst = prs.slides._sldIdLst
    while len(sldIdLst) > keep:
        sldId = sldIdLst[-1]
        rId = sldId.rId
        prs.part.drop_rel(rId)
        sldIdLst.remove(sldId)


def replace_text_in_shape(shape, replacements: list[tuple[str, str]]) -> None:
    if not getattr(shape, "has_text_frame", hasattr(shape, "text_frame")):
        return
    for para in shape.text_frame.paragraphs:
        for run in para.runs:
            txt = run.text
            for old, new in replacements:
                if old in txt:
                    txt = txt.replace(old, new)
            run.text = txt
        full = para.text
        changed = False
        for old, new in replacements:
            if old in full:
                full = full.replace(old, new)
                changed = True
        if changed and para.runs:
            cur_joined = "".join(r.text for r in para.runs)
            if cur_joined != full:
                para.runs[0].text = full
                for r in para.runs[1:]:
                    r.text = ""


def replace_table_cells(table, replacements: list[tuple[str, str]]) -> None:
    for row in table.rows:
        for cell in row.cells:
            replace_text_in_shape(cell, replacements)


def set_notes(slide, text: str) -> None:
    slide.notes_slide.notes_text_frame.text = text


def remove_shape(shape) -> None:
    el = shape._element
    el.getparent().remove(el)


def replace_picture(slide, old_pic, img_path: Path) -> None:
    pos = (old_pic.left, old_pic.top, old_pic.width, old_pic.height)
    remove_shape(old_pic)
    slide.shapes.add_picture(str(img_path), *pos)


def add_box(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    fill_rgb: RGBColor,
    border_rgb: RGBColor | None = None,
    rounded: bool = True,
):
    shape_type = 5 if rounded else 1  # ROUNDED_RECTANGLE=5, RECTANGLE=1
    sh = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.fill.solid()
    sh.fill.fore_color.rgb = fill_rgb
    if border_rgb is not None:
        sh.line.color.rgb = border_rgb
        sh.line.width = Pt(1.0)
    else:
        sh.line.fill.background()
    return sh


def add_textbox(
    slide,
    text: str,
    x: float,
    y: float,
    w: float,
    h: float,
    *,
    font_name: str = "PingFang SC",
    size_pt: float = 12.0,
    bold: bool = False,
    color: RGBColor = RGBColor(0x1E, 0x29, 0x3B),
    align: PP_ALIGN = PP_ALIGN.LEFT,
    anchor: MSO_ANCHOR = MSO_ANCHOR.TOP,
    word_wrap: bool = True,
):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = word_wrap
    tf.margin_left = tf.margin_right = Inches(0.04)
    tf.margin_top = tf.margin_bottom = Inches(0.02)
    tf.vertical_anchor = anchor
    lines = text.split("\n")
    for idx, line in enumerate(lines):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(3)
        p.text = line
        for run in p.runs:
            run.font.name = font_name
            run.font.size = Pt(size_pt)
            run.font.bold = bold
            run.font.color.rgb = color
    return tb


def style_cell(
    cell,
    text: str,
    *,
    font_name: str = "PingFang SC",
    size_pt: float = 10.5,
    bold: bool = False,
    color: RGBColor = RGBColor(0x1E, 0x29, 0x3B),
    fill: RGBColor | None = None,
    align: PP_ALIGN = PP_ALIGN.CENTER,
) -> None:
    cell.vertical_anchor = MSO_ANCHOR.MIDDLE
    cell.margin_left = Inches(0.06)
    cell.margin_right = Inches(0.06)
    cell.margin_top = Inches(0.02)
    cell.margin_bottom = Inches(0.02)
    if fill is not None:
        cell.fill.solid()
        cell.fill.fore_color.rgb = fill
    tf = cell.text_frame
    tf.clear()
    tf.word_wrap = True
    lines = text.split("\n")
    for idx, line in enumerate(lines):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.alignment = align
        p.text = line
        for run in p.runs:
            run.font.name = font_name
            run.font.size = Pt(size_pt)
            run.font.bold = bold
            run.font.color.rgb = color


def add_full_header_footer(slide, cat: str, title: str, page_tag: str) -> None:
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = RGBColor(0xFF, 0xFF, 0xFF)
    add_textbox(
        slide, cat, 0.65, 0.28, 7.50, 0.30,
        size_pt=11.0, bold=True, color=RGBColor(0x03, 0x69, 0xA1),
    )
    add_textbox(
        slide, title, 0.65, 0.56, 12.00, 0.56,
        size_pt=24.0, bold=True, color=RGBColor(0x0F, 0x29, 0x42),
    )
    add_box(slide, 0.65, 1.15, 12.03, 0.018, RGBColor(0xCB, 0xD5, 0xE1), rounded=False)
    add_textbox(
        slide, "数字孪生与 SDN 驱动的数据中心东西向网络安全及弹性运维系统",
        0.65, 7.05, 9.50, 0.28, size_pt=9.5, color=RGBColor(0x64, 0x74, 0x8B),
    )
    add_textbox(
        slide, page_tag, 11.30, 7.05, 1.38, 0.28,
        size_pt=9.5, color=RGBColor(0x64, 0x74, 0x8B), align=PP_ALIGN.RIGHT,
    )


def update_full_deck() -> None:
    path = ROOT_DIR / "校赛答辩PPT.pptx"
    prs = Presentation(str(path))
    trim_slides(prs, keep=10)

    # --- Slide 1: Cover ---
    s1 = prs.slides[0]
    pic1 = next((sh for sh in s1.shapes if sh.shape_type == 13), None)
    if pic1 is not None:
        replace_picture(s1, pic1, ROOT_DIR / "docs/app_screenshots/01_twin_physical_ddos.png")
    for sh in s1.shapes:
        replace_text_in_shape(sh, [
            ("“网络快环 + 热力慢环”双闭环智能运维平台",
             "“物理前瞻 + 在线自校准 + 防热乒乓”网-热-空数字孪生平台"),
            ("Three.js 物理孪生 · OpenFlow 1.3 · 10 Hz 实时计算",
             "Three.js 物理孪生 · OpenFlow 1.3 (8 级栈) · 10 Hz 实时计算"),
        ])

    # --- Slide 2: Tier-1 DCN Pain Points (CloudFabric / ACI) ---
    s2 = prs.slides[1]
    for sh in list(s2.shapes):
        replace_text_in_shape(sh, [
            ("直击传统机房与商用 SDN 的三大盲区", "直击现行大厂 DCN（CloudFabric / ACI）三大代差痛点"),
            ("机房现场三大真实痛点", "权威调研与顶会印证的三大痛点"),
            ("架构定位定性对比（非硬件基准测试）", "对标现行大厂 DCN 架构对比（非硬件线速对比）"),
            ("定位：不比单机线速转发，聚焦“网络-物理-热力”跨域协同与对抗闭环原型。",
             "定位：微隔离与毫秒快切作为 DCN 底座基础能力，聚焦上述三大跨域代差痛点。"),
        ])
        if sh.has_text_frame and ("东西向安全黑盒" in sh.text_frame.text or "分域隔离现状" in sh.text_frame.text):
            sh.text_frame.clear()
            tf = sh.text_frame
            tf.word_wrap = True
            bullets = [
                "•  分域隔离现状（Uptime Institute）：多数机房 DCIM 仍停留在监控与告警阶段，对自动化直控机电制冷设备持谨慎态度，网络与动环长期“两张皮”。",
                "•  热缓冲收窄风险（NDSS'18 Gao 等）：高密节能机房制冷冗余收窄；大流量突防后仅靠本地限流，高包频残余洪泛叠加 ToR 负载仍可推高局部热负荷。",
                "•  空间与流表割裂：大厂逻辑实体与 42U 物理机柜跨系统拼接，冷通道现场排障易漂移、难零门槛上手。",
            ]
            for idx, b in enumerate(bullets):
                p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
                p.space_after = Pt(12)
                p.text = b
                for r in p.runs:
                    r.font.name = "PingFang SC"
                    r.font.size = Pt(13.0)
                    r.font.color.rgb = RGBColor(0x1E, 0x29, 0x3B)
        if sh.has_table:
            tbl = sh.table
            rows_s2 = [
                ["评估维度", "华为 CloudFabric+NetEco / 思科 ACI", "本系统架构改进"],
                ["数字地图", "NCE-Fabric 网络数字地图侧重配置/意图校验\n未见把 NetEco 热裕量纳入转发策略", "0.89 ms 三策略物理前瞻\n+ 在线自校准 + 防热乒乓"],
                ["空间同源", "逻辑实体与 42U 资产\n靠 CMDB 异步拼接易漂移", "单协议 dcn-twin/1.0\n3D↔42U↔流表原生同源"],
                ["生态巡检", "重型控制集群 + 芯片绑定\n主控偏总控室 PC", "开放 OpenFlow 1.3 标准\n+ 离线扫码 iPad 冷通道"],
            ]
            for r_i, r_vals in enumerate(rows_s2):
                for c_i, val in enumerate(r_vals):
                    is_hdr = r_i == 0
                    style_cell(
                        tbl.cell(r_i, c_i), val,
                        size_pt=10.5 if not is_hdr else 11.0,
                        bold=is_hdr or c_i == 0 or c_i == 2,
                        color=RGBColor(0xFF, 0xFF, 0xFF) if is_hdr else (
                            RGBColor(0x00, 0x6B, 0x62) if c_i == 2 else RGBColor(0x1E, 0x29, 0x3B)
                        ),
                        fill=RGBColor(0x0F, 0x29, 0x42) if is_hdr else (
                            RGBColor(0xF8, 0xFA, 0xFC) if r_i % 2 == 1 else RGBColor(0xFF, 0xFF, 0xFF)
                        ),
                        align=PP_ALIGN.LEFT,
                    )
    set_notes(
        s2,
        "【0:20–0:55 痛点与大厂对标】微隔离和毫秒快切是大厂已有的 DCN 底座；我们瞄准的是现行 CloudFabric+NetEco / ACI 的三大真痛点："
        "数字地图缺物理热前瞻、CMDB 异步拼接易漂移、芯片绑定且缺冷通道现场闭环。同赛道调研显示：Forward Networks / IRTF NDT / Batfish(NSDI'15) / Minesweeper(SIGCOMM'17) 网络孪生与 Cadence Reality DC(6SigmaDCX) CFD 热孪生互不跨界，RFC 8955 / Poseidon TABLE I 属流量清洗侧；Uptime Institute 调研与 NDSS 2018 支撑宏观前提。",
    )

    # --- Slide 3: Architecture + Tech Stack Trade-offs ---
    s3 = prs.slides[2]
    for sh in s3.shapes:
        replace_text_in_shape(sh, [
            ("功耗/出风温求解 · CRAC 热点 PUE · 动态 Meter 与 33.8°C 越限调度",
             "第一性原理显热 · 在线热导自校准 · 0.89 ms 三策略前瞻 + 硬联锁"),
            ("2 Spine + 4 Leaf + 8 Host · ovs-ofctl 真实流表 · mnexec 并发测丢包",
             "8 机柜最小完备对照 · 主动 8 级 OF1.3 (vs 反应式/ASIC) · 物理白盒 (vs CFD/黑盒) · Web+iPad"),
        ])

    # --- Slide 4: Core Mechanism (0.89 ms 3-Strategy + Calibration + Anti-PingPong) ---
    s4 = prs.slides[3]
    for sh in s4.shapes:
        replace_text_in_shape(sh, [
            ("省下清洗资源：轻载（3G）本地压至 1.32%，峰值 33.63°C 留足 0.17°C 余量，清洗占用 0%。",
             "省下清洗资源：3G 本地压至 1.32%，峰值 33.63°C（余量 0.17°C），省清洗 100%（分界 3–3.5G）。"),
            ("第二环：孪生前瞻慢环（0.58 ms 预演）",
             "第二环：孪生前瞻慢环（0.89 ms 三策略）"),
            ("不等机柜发烫，0.58 ms 预演 30s 算清 Meter 将越线（34.31°C），解决“温度计只能事后救火”。",
             "并行推演 Meter / Scrub@B3 / Hybrid 未来 30s，结合在线热导自校准实时辨识风道漂移。"),
            ("在 A2 仅 ~33.2°C 时抢先牵引至 B3（32.71°C）且配实测硬联锁兜底，0.0 s 零越限。",
             "9G 在 A2 仅 ~33.2°C 时抢先迁至 B3（32.71°C），0.0 s 零越限、PUE 1.341 → 1.281。"),
            ("毫秒级 SDN 为分钟级 CRAC 空调抢出热裕量（全机房 PUE 1.341 → 1.281）。",
             "若 B3 冷却降额将越线，则拒迁并启用核心层 prio=320 防热乒乓削峰，常驻硬联锁兜底。"),
        ])
    set_notes(
        s4,
        "【1:25–2:00 核心机制】网络快环 0.4s 收敛 Meter 至 1.52G；孪生慢环在 0.89 ms 内结合在线热导自校准并行推演 Meter / Scrub@B3 / Hybrid 三路 30s 轨迹："
        "3G 轻载省清洗 100%（分界 3–3.5G）；9G 抢先迁至 B3 实现 0.0s 零越限；若 B3 自身降额有热乒乓风险则启用核心层 prio=320 协同降载，并配独立硬联锁。",
    )

    # --- Slide 5: Dual-End UI ---
    s5 = prs.slides[4]
    pics5 = sorted([sh for sh in s5.shapes if sh.shape_type == 13], key=lambda x: x.left)
    if len(pics5) >= 2:
        replace_picture(s5, pics5[0], ROOT_DIR / "docs/app_screenshots/01_twin_physical_ddos.png")
        replace_picture(s5, pics5[1], ROOT_DIR / "docs/app_screenshots/04_pad_field_console.png")
    for sh in s5.shapes:
        replace_text_in_shape(sh, [
            ("（4场景+复位）", "（5场景含防热乒乓+复位）"),
        ])
    set_notes(
        s5,
        "【2:00–2:30 界面总览与切入实机】左边是 3D 大屏，上方新增了「⑤ 防热乒乓 (B3降额)」在内共 6 键剧本与在线热导自校准面板；右边是 iPad 巡检端。接下来切入实机演示。",
    )

    # --- Slide 6: 60s 5-Arm Ablation ---
    s6 = prs.slides[5]
    old_shot6 = next((sh for sh in s6.shapes if sh.shape_type == 13 and sh.left.inches < 5.0), None)
    if old_shot6 is not None:
        replace_picture(s6, old_shot6, ROOT_DIR / "docs/app_screenshots/02_twin_thermal_hotspot.png")
    old_chart = next((sh for sh in s6.shapes if sh.shape_type == 13 and sh.left.inches > 5.0), None)
    if old_chart is not None:
        replace_picture(s6, old_chart, ROOT_DIR / "docs/charts/ablation_thermal_pue.png")
    set_notes(
        s6,
        "【2:30–3:15 实测成效一：DDoS 五方案消融】公平被动阈值仍会冲破红线至 33.98°C（超温 0.2s）；孪生前瞻以 0.89 ms 预演将 9G 峰值压至 33.20°C（0.0s 零越限、功耗降 21.9%、B3 升至 32.71°C），"
        "3G 省清洗 100%（分界 3–3.5G，26 组扫描中 17 组保持）。如评委追问模型漂移或 B3 过热，可翻至备用页 A1。",
    )

    # --- Slide 7: DCN Foundation (42U + 8-level Stack) ---
    s7 = prs.slides[6]
    old_shot7 = next((sh for sh in s7.shapes if sh.shape_type == 13), None)
    if old_shot7 is not None:
        replace_picture(s7, old_shot7, ROOT_DIR / "docs/app_screenshots/03_twin_42u_micro_seg.png")
    for sh in s7.shapes:
        replace_text_in_shape(sh, [
            ("精准定位与 7 级流表控制", "精准定位与 8 级流表控制（DCN 底座）"),
            ("42U 槽位映射与 OpenFlow 1.3 零误伤精准阻断",
             "42U 原生同源映射与 8 级 OpenFlow 1.3 底座能力"),
            ("7 级", "8 级"),
        ])
    set_notes(
        s7,
        "【实测成效二：东西向微隔离（DCN 底座能力）】面对绕过边界防火墙的横向扫描，系统基于模拟端口遥测计数器"
        "（≥20 kpps 且 ≥4 扇出，1.2s 窗）锁定 Rack-A2 18U 的 host3 与 s2-eth3 端口。"
        "在 8 级 OpenFlow 1.3 栈中下发 priority=400 端口级 DROP 流表后，Mininet 实测 100% 阻断探测包，同柜 host4 零误伤。",
    )

    # --- Slide 8: VM Benchmark ---
    s8 = prs.slides[7]
    old_chart8 = next((sh for sh in s8.shapes if sh.shape_type == 13), None)
    if old_chart8 is not None:
        replace_picture(s8, old_chart8, ROOT_DIR / "docs/charts/ablation_loss_latency.png")

    # --- Slide 9: Roadmap ---
    s9 = prs.slides[8]
    for sh in s9.shapes:
        replace_text_in_shape(sh, [
            ("双闭环内核：10 Hz 求解 + 30s 前瞻预演与硬联锁。",
             "双闭环内核：10 Hz + 0.89 ms 三策略前瞻 + 在线自校准 + 防热乒乓。"),
        ])

    # --- Slide 10: Summary & Invite ---
    s10 = prs.slides[9]
    for sh in s10.shapes:
        replace_text_in_shape(sh, [
            ("4G 省清洗 100%", "3G 省清洗 100%"),
            ("一键点击「6分钟剧本」，体验秒级 / 毫秒级闭环处置。",
             "一键点击「6分钟剧本」（含防热乒乓），体验全自动闭环处置。"),
        ])
    set_notes(
        s10,
        "【5:15–5:45 总结与邀请】总结：0.00% 稳态丢包、9G A2 功耗降 21.9%（0.0s 零越限、3G 省清洗 100%）、24.4 ms OVS 下发，且具备在线热导自校准与 prio=320 防热乒乓能力。欢迎评委体验！",
    )

    # --- Backup Slide 11 (A1): Online Calibration, Anti-PingPong & Sensitivity ---
    blank_layout = prs.slide_layouts[6]
    s11 = prs.slides.add_slide(blank_layout)
    add_full_header_footer(
        s11,
        "备用页 A1  模型鲁棒性深度验证（评委追问时展示）",
        "在线热导自校准 + 防热乒乓（B3 降额 -25%）实证与边界",
        "备用页 A1",
    )
    s11.shapes.add_picture(
        str(ROOT_DIR / "docs/app_screenshots/05_twin_antipingpong.png"),
        Inches(0.65), Inches(1.32), Inches(5.85), Inches(3.51),
    )
    add_box(s11, 0.65, 4.95, 5.85, 1.85, RGBColor(0xF8, 0xFA, 0xFC), RGBColor(0xCB, 0xD5, 0xE1))
    add_textbox(
        s11,
        "实机自校准与防热乒乓截图说明（剧本 ⑤）\n"
        "• 在线辨识：空闲 5s 内自动识别 B3 风量漂移 -25.0%（A2 +0.0%）。\n"
        "• 拒迁决策：30s 推演发现 Scrub@B3 将使 B3 飙至 35.6°C [热乒乓越线]，\n"
        "  系统拒绝盲目迁引，启用核心层 prio=320 上游削峰（双柜 < 33.8°C）。",
        0.78, 5.05, 5.60, 1.65, size_pt=10.5, color=RGBColor(0x1E, 0x29, 0x3B),
    )

    # Right Top Table 1: Anti-PingPong (B3 -25%, 9G)
    add_textbox(s11, "1. 防热乒乓对比（B3 冷却降额 -25%，9.0 Gbps DDoS）", 6.72, 1.30, 5.96, 0.32, size_pt=12.0, bold=True, color=RGBColor(0x0F, 0x29, 0x42))
    t1_shape = s11.shapes.add_table(3, 5, Inches(6.72), Inches(1.65), Inches(5.96), Inches(1.65))
    t1 = t1_shape.table
    for i, w in enumerate([1.85, 1.05, 1.15, 0.90, 1.01]):
        t1.columns[i].width = Inches(w)
    t1_rows = [
        ["策略", "A2 峰值/超温", "B3 峰值/超温", "丢包/PUE", "判定"],
        ["盲目牵引至 B3", "32.08°C / 0.0s", "35.61°C / 54.7s", "0.0% / 1.340", "✗ 转移过热"],
        ["本系统 prio=320", "33.32°C / 0.0s", "32.84°C / 0.0s", "4.5% / 1.292", "✓ 双柜零越限"],
    ]
    for r_i, row in enumerate(t1_rows):
        for c_i, val in enumerate(row):
            is_hdr = r_i == 0
            is_good = r_i == 2 and c_i in (1, 2, 4)
            is_bad = r_i == 1 and c_i in (2, 4)
            style_cell(
                t1.cell(r_i, c_i), val, size_pt=9.5,
                bold=is_hdr or c_i == 0 or is_good or is_bad,
                color=RGBColor(0xFF, 0xFF, 0xFF) if is_hdr else (
                    RGBColor(0x00, 0x6B, 0x62) if is_good else (RGBColor(0xB4, 0x53, 0x09) if is_bad else RGBColor(0x1E, 0x29, 0x3B))
                ),
                fill=RGBColor(0x0F, 0x29, 0x42) if is_hdr else (
                    RGBColor(0xEC, 0xFD, 0xF5) if r_i == 2 else RGBColor(0xF8, 0xFA, 0xFC)
                ),
                align=PP_ALIGN.LEFT if c_i in (0, 4) else PP_ALIGN.CENTER,
            )

    # Right Bottom Table 2: Online Calibration & Sensitivity Summary
    add_textbox(s11, "2. 在线热导自校准（A2 -8%）与 26 组敏感度边界", 6.72, 3.48, 5.96, 0.32, size_pt=12.0, bold=True, color=RGBColor(0x0F, 0x29, 0x42))
    t2_shape = s11.shapes.add_table(5, 4, Inches(6.72), Inches(3.83), Inches(5.96), Inches(2.97))
    t2 = t2_shape.table
    for i, w in enumerate([1.75, 1.35, 1.35, 1.51]):
        t2.columns[i].width = Inches(w)
    t2_rows = [
        ["验证项", "静态标称 (OFF)", "在线自校准 (ON)", "边界结论"],
        ["3.0G (A2 -8%)", "预测 33.31°C (低估)\n峰值 33.76°C", "辨识 -8.0%\n预测 34.12°C · 峰 33.61°C", "✓ 准确预演并压低峰值"],
        ["9.0G (A2 -8%)", "34.00°C / 0.3s\n硬联锁压回", "辨识 -8.0%\n34.00°C / 0.3s 压回", "△ 失配仍越线 0.3s\n零越限限标称精度内"],
        ["26 组 OAT 扫描", "稳态合规 25/26", "峰值零越限 23/26", "3–3.5G 分级保持 17/26"],
        ["6 组失配其余 5 组", "—", "3G & 9G 均 0.0 s 越限", "✓ 模型失配下稳健"],
    ]
    for r_i, row in enumerate(t2_rows):
        for c_i, val in enumerate(row):
            is_hdr = r_i == 0
            style_cell(
                t2.cell(r_i, c_i), val, size_pt=9.2,
                bold=is_hdr or c_i == 0,
                color=RGBColor(0xFF, 0xFF, 0xFF) if is_hdr else RGBColor(0x1E, 0x29, 0x3B),
                fill=RGBColor(0x0F, 0x29, 0x42) if is_hdr else (
                    RGBColor(0xF8, 0xFA, 0xFC) if r_i % 2 == 1 else RGBColor(0xFF, 0xFF, 0xFF)
                ),
                align=PP_ALIGN.LEFT,
            )
    set_notes(s11, "【备用页 A1】用于回答模型漂移、Plant–Twin 失配（-8% 仍越线 0.3s，零越限仅在标称精度内成立）、B3 热乒乓（35.61°C vs 32.84°C）与 26 组敏感度边界。")

    # --- Backup Slide 12 (A2): Literature, Honest Boundaries & 5D Tech Stack ---
    s12 = prs.slides.add_slide(blank_layout)
    add_full_header_footer(
        s12,
        "备用页 A2  学术依据、诚实边界与技术选型（评委追问时展示）",
        "权威文献/行业调研背书、三条诚实边界与五维工程选型",
        "备用页 A2",
    )
    add_box(s12, 0.65, 1.30, 5.90, 2.05, RGBColor(0xF0, 0xF9, 0xFF), RGBColor(0x7D, 0xD3, 0xFC))
    add_textbox(
        s12,
        "权威文献与行业/数字孪生调研背书\n"
        "• 热攻击/能耗：Gao (SIGMETRICS'17/NDSS'18/TDSC'22)；Islam, Ren & Wierman (CCS'17/18)；\n"
        "  Xu (NDSS'14)；Poseidon (NDSS'20 TABLE I)；Moore (ATC'05 COP)。\n"
        "• 网-热割裂：Zhang, W. (IEEE COMST'16)；Ilager & Buyya (2021)；Uptime Institute 近年调研。\n"
        "• 行业数字孪生分叉：Forward Networks / IRTF NDT / Batfish(NSDI'15) / Minesweeper(SIGCOMM'17)\n"
        "  管网络验证；Cadence Reality DC (6SigmaDCX) 管 CFD 热场，两条孪生工具链互不跨界。",
        0.80, 1.36, 5.60, 1.94, size_pt=9.3, color=RGBColor(0x0F, 0x29, 0x42),
    )
    add_box(s12, 6.78, 1.30, 5.90, 2.05, RGBColor(0xFF, 0xF7, 0xED), RGBColor(0xFD, 0xBA, 0x74))
    add_textbox(
        s12,
        "三条必须诚实承认的工程边界\n"
        "1. “Meter 后残余洪泛越 33.8°C”属模型内推演（ToR 10G 为归一化满载刻度，\n"
        "   时间常数 0.8s 为演示压缩），尚未在真实物理机房做热实测。\n"
        "2. 尚无年度运维频次统计，定性为高密机房趋势下的跨域耦合风险。\n"
        "3. 商用 SDN 具备开放 API 可二次开发，差异在现行架构未内置而非做不到。",
        6.93, 1.38, 5.60, 1.90, size_pt=10.0, color=RGBColor(0x7C, 0x2D, 0x12),
    )

    add_textbox(s12, "五维核心技术选型与工程权衡（Why This Stack?）", 0.65, 3.45, 12.0, 0.30, size_pt=11.5, bold=True, color=RGBColor(0x0F, 0x29, 0x42))
    t3_shape = s12.shapes.add_table(6, 4, Inches(0.65), Inches(3.78), Inches(12.03), Inches(3.05))
    t3 = t3_shape.table
    for i, w in enumerate([2.10, 3.15, 2.55, 4.23]):
        t3.columns[i].width = Inches(w)
    t3_rows = [
        ["选型维度", "我们的选择", "放弃的替代方案", "核心工程权衡理由"],
        ["1. 热预测求解器", "第一性原理显热 + 0.89 ms 前瞻 + 在线 G_th 自校准", "三维 CFD；LSTM / DRL 黑盒", "CFD 分钟级太慢（列为 V3.0 校准）；黑盒缺标注且外推不可控"],
        ["2. 控制面与真机", "主动式 8 级 OpenFlow 1.3 + NetworkEngine 双引擎", "反应式 Ryu；私有 ASIC；纯动画", "仿真全量验证 8 级；VM 归档表覆盖既有底座，0x3ed 已补齐代码待实测"],
        ["3. 通信与计算架构", "FastAPI + 单一 10 Hz WebSocket (dcn-twin/1.0)", "REST 轮询；NCE+NetEco+CMDB 拼接", "单协议原生绑定 42U/流表/热场防漂移；演示与消融同核 SimEngine"],
        ["4. 3D 与现场终端", "Web (React + Three.js + ECharts) + 离线扫码 iPad", "Unity / Unreal；纯 PC 总控屏", "零安装扫码直连进冷通道；所有资产本地打包 0 外网请求"],
        ["5. 拓扑与实验规模", "2 Spine + 4 Leaf + 8 Host + B3 + B4 (8 机柜)", "4 节点玩具；百柜超大规模", "最小完备对照：2 Spine 验快切、2 Host 验零误伤、B3 验防热乒乓"],
    ]
    for r_i, row in enumerate(t3_rows):
        for c_i, val in enumerate(row):
            is_hdr = r_i == 0
            style_cell(
                t3.cell(r_i, c_i), val, size_pt=9.2,
                bold=is_hdr or c_i == 0 or c_i == 1,
                color=RGBColor(0xFF, 0xFF, 0xFF) if is_hdr else (
                    RGBColor(0x00, 0x6B, 0x62) if c_i == 1 else RGBColor(0x1E, 0x29, 0x3B)
                ),
                fill=RGBColor(0x0F, 0x29, 0x42) if is_hdr else (
                    RGBColor(0xF8, 0xFA, 0xFC) if r_i % 2 == 1 else RGBColor(0xFF, 0xFF, 0xFF)
                ),
                align=PP_ALIGN.LEFT,
            )
    set_notes(s12, "【备用页 A2】用于回答痛点文献依据、行业数字孪生对标（Q31：Forward Networks / IRTF NDT / Batfish NSDI'15 / Minesweeper SIGCOMM'17 vs Cadence Reality DC）、三条诚实边界及技术栈选型权衡（Why This Stack）。")

    prs.save(str(path))
    print("Updated", path, f"({len(prs.slides)} slides)")


def update_projection_deck() -> None:
    path = ROOT_DIR / "output/校赛答辩PPT-投影版.pptx"
    prs = Presentation(str(path))
    trim_slides(prs, keep=10)

    # --- Slide 1 ---
    s1p = prs.slides[0]
    pic1p = next((sh for sh in s1p.shapes if sh.shape_type == 13), None)
    if pic1p is not None:
        replace_picture(s1p, pic1p, ROOT_DIR / ".presentation-redesign/cover.png")

    # --- Slide 2: Tier-1 DCN Pain Points ---
    s2 = prs.slides[1]
    for sh in s2.shapes:
        replace_text_in_shape(sh, [
            ("仅靠限流难以消除机柜过热", "对标大厂 DCN（CloudFabric / ACI）三大代差"),
            ("入口限流可压低丢包，但残余洪泛压满主机 CPU 叠加入口开销仍会引发局部过热。",
             "微隔离与快切作底座；聚焦数字地图缺热前瞻、CMDB 漂移与总控割裂三大痛点。"),
            ("NCE/ACI 静态地图与 NetEco 热图分域，缺 30s 物理前瞻", "NCE/ACI 数字地图与 NetEco 热图分域，缺 30s 物理前瞻"),
            ("能看到丢包，未必能判断机柜是否过热", "NCE/ACI 静态地图与 NetEco 热图分域，缺 30s 物理前瞻"),
            ("能看到热点，仍需定位对应的网络路径", "逻辑实体与 42U 靠 CMDB 拼接，单协议原生防漂移"),
            ("从告警定位到机柜槽位与端口，才能精准处置", "重集群强绑定 vs OpenFlow 1.3 + iPad 冷通道闭环"),
        ])
    set_notes(
        s2,
        "0:20–0:55  痛点与大厂对标\n"
        "微隔离和毫秒快切是大厂已有的底座能力；我们对比的是华为 CloudFabric+NetEco / 思科 ACI 在静态数字地图、CMDB 拼接漂移与冷通道协同上的三大痛点。"
        "同赛道调研：Forward Networks / IRTF NDT / Batfish(NSDI'15) / Minesweeper(SIGCOMM'17) 网络孪生与 Cadence Reality DC(6SigmaDCX) 热孪生互不跨界；RFC 8955 / Poseidon TABLE I 属边界清洗侧。\n\n资料\ndocs/ablation_experiment.md：五方案稳态对比",
    )

    # --- Slide 4: 0.89 ms 3-Strategy + Calibration + Anti-PingPong ---
    s4 = prs.slides[3]
    for sh in s4.shapes:
        replace_text_in_shape(sh, [
            ("0.58 ms 预演 30s：3G 省清洗 100%；9G 越线前抢先迁至 B3，0.0s 超温。",
             "0.89 ms 三策略预演 + 在线自校准：3G 省清洗；9G 零越限；B3 降额防热乒乓。"),
            ("监测目标机柜出风温", "三策略推演 + 自校准"),
            ("温度越限，分流到清洗机柜", "正常迁 B3；B3 降额则 prio=320 削峰"),
        ])
    set_notes(
        s4,
        "1:25–2:00  原理\n"
        "网络快环 0.4s 调节限流；孪生慢环在 0.89 ms 内结合在线热导自校准推演 Meter / Scrub@B3 / Hybrid 三路 30s 轨迹："
        "3G 省清洗 100%（分界 3–3.5G）；9G 抢先迁至 B3（32.71°C，0.0s 越限）；B3 降额时触发 prio=320 防热乒乓，常驻硬联锁兜底。",
    )

    # --- Slide 5: Dual-End ---
    s5 = prs.slides[4]
    pics5p = sorted([sh for sh in s5.shapes if sh.shape_type == 13], key=lambda x: x.left)
    if len(pics5p) >= 2:
        replace_picture(s5, pics5p[0], ROOT_DIR / "docs/app_screenshots/01_twin_physical_ddos.png")
        replace_picture(s5, pics5p[1], ROOT_DIR / "docs/app_screenshots/04_pad_field_console.png")
    for sh in s5.shapes:
        replace_text_in_shape(sh, [
            ("（4场景+复位）", "（5场景含防热乒乓+复位）"),
        ])
    set_notes(
        s5,
        "2:00–2:30  双端演示\n"
        "先指左边的三维视图，再指右边的手持端。演示时大屏与 iPad 已连到同一局域网，支持「6分钟一键剧本」（5场景含防热乒乓+复位），"
        "邀请评委观察机柜定位和 10 Hz 业务/热力指标如何实时同步。\n\n资料\ndocs/app_screenshots：01、04 v1.1 实机截图",
    )

    # --- Slide 6: Rebuild clean 5-arm comparison ---
    s6 = prs.slides[5]
    for sh in list(s6.shapes):
        replace_text_in_shape(sh, [
            ("对比 9G 重载防过热与 4G 轻载省清洗，本系统唯一无短板。",
             "对比 9G 重载防过热与 3G 轻载省清洗，本系统唯一无短板。"),
        ])
    to_remove = list(s6.shapes)[4:]
    for sh in to_remove:
        remove_shape(sh)

    col_xs = [0.67, 4.05, 5.75, 7.80, 9.85]
    col_ws = [3.20, 1.55, 1.85, 1.85, 2.82]
    C_INK = RGBColor(0x14, 0x26, 0x3B)
    C_MUTED = RGBColor(0x4C, 0x60, 0x73)
    C_TEAL = RGBColor(0x00, 0x6B, 0x62)
    C_WARN = RGBColor(0x9A, 0x45, 0x2B)
    C_EDGE = RGBColor(0xC8, 0xD7, 0xE5)
    C_LIGHT = RGBColor(0xE2, 0xF3, 0xEF)

    headers = ["方案", "9G 丢包", "9G 峰值(超温)", "9G A2 功耗", "3G 清洗占用"]
    for j, htxt in enumerate(headers):
        add_textbox(
            s6, htxt, col_xs[j], 2.00, col_ws[j], 0.45,
            font_name="SimSun", size_pt=17, bold=True, color=C_MUTED,
            align=PP_ALIGN.LEFT if j == 0 else PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE, word_wrap=False,
        )

    rows = [
        ("无策略 (Baseline)", "84.29%", "35.72°C (54.5s)", "1.71 kW", "0.0%"),
        ("仅网络限流 (1.52G)", "1.32%", "34.39°C (54.2s)", "1.51 kW", "0.0%"),
        ("静态常开清洗", "0.00%", "33.20°C (0.0s)", "1.18 kW", "99.3% 浪费"),
        ("公平被动阈值 (无孪生)", "0.00%", "33.98°C (0.2s)", "1.18 kW", "0.0%"),
        ("孪生前瞻闭环 (本系统)", "0.00%", "33.20°C (0.0s)", "1.18 kW", "0.0% 按需"),
    ]
    row_ys = [2.52, 3.10, 3.68, 4.26, 4.84]
    for i, row in enumerate(rows):
        y = row_ys[i]
        if i < 4:
            add_box(s6, 0.67, y - 0.05, 12.00, 0.015, C_EDGE, rounded=False)
        else:
            add_box(s6, 0.67, y - 0.04, 12.00, 0.58, C_LIGHT, rounded=False)
        for j, val in enumerate(row):
            is_warn = (i == 0 and j in (1, 2)) or (i == 1 and j == 2) or (i == 2 and j == 4) or (i == 3 and j == 2)
            col = C_TEAL if i == 4 else (C_WARN if is_warn else C_INK)
            add_textbox(
                s6, val, col_xs[j], y, col_ws[j], 0.50,
                font_name="SimSun", size_pt=18 if j in (0, 2, 4) else 19,
                bold=(i == 4 or j == 0 or is_warn), color=col,
                align=PP_ALIGN.LEFT if j == 0 else PP_ALIGN.RIGHT, anchor=MSO_ANCHOR.MIDDLE, word_wrap=False,
            )

    add_textbox(
        s6, "孪生前瞻 0.0s 越限 · A2 功耗降 21.9% · 3G 省清洗 100%",
        0.67, 5.58, 11.98, 0.55, font_name="SimSun", size_pt=25, bold=True, color=C_TEAL, word_wrap=False,
    )
    add_textbox(
        s6, "10 Hz 可复现仿真 (run_ablation.py)，第 10–60 秒均值；清洗柜 B3 升至 32.71°C（分界 3–3.5G，17/26 组保持）。",
        0.67, 6.38, 11.80, 0.42, font_name="SimSun", size_pt=14.5, color=C_MUTED,
    )
    set_notes(
        s6,
        "2:30–3:15  仿真结果\n"
        "五方案对比直接回答为什么需要数字孪生：公平被动热阈值仍冲破红线至 33.98°C（0.2s）；孪生前瞻 9G 峰值 33.20°C（0.0s 越限、A2 功耗降 21.9%），"
        "3G 省清洗 100%（分界 3–3.5G，17/26 组保持）。失配与防热乒乓详见备用页 A1。",
    )

    # --- Slide 7 ---
    s7p = prs.slides[6]
    pic7p = next((sh for sh in s7p.shapes if sh.shape_type == 13), None)
    if pic7p is not None:
        replace_picture(s7p, pic7p, ROOT_DIR / ".presentation-redesign/inspection.png")

    # --- Slide 10 ---
    s10 = prs.slides[9]
    set_notes(
        s10,
        "5:20–5:45  体验或收尾\n"
        "请评委点击顶部「6分钟剧本」（含防热乒乓与复位）体验全自动闭环处置。欢迎提问！",
    )

    # --- Backup Slide 11 (A1) & 12 (A2) for Projection Deck ---
    blank_layout = prs.slide_layouts[-1]
    s11p = prs.slides.add_slide(blank_layout)
    s11p.background.fill.solid()
    s11p.background.fill.fore_color.rgb = RGBColor(0xF8, 0xFA, 0xFC)
    add_textbox(s11p, "备用页 A1", 0.67, 0.36, 10.94, 0.30, font_name="SimSun", size_pt=14, bold=True, color=C_TEAL)
    add_textbox(s11p, "在线热导自校准与防热乒乓（B3 降额 -25%）实证", 0.67, 0.72, 11.98, 0.62, font_name="SimSun", size_pt=28, bold=True, color=C_INK)
    s11p.shapes.add_picture(str(ROOT_DIR / "docs/app_screenshots/05_twin_antipingpong.png"), Inches(0.67), Inches(1.50), Inches(5.60), Inches(3.36))
    add_textbox(s11p, "实机剧本 ⑤：自动辨识 B3 -25.0% 漂移 -> 拒绝盲迁 -> prio=320 削峰", 0.67, 4.98, 5.60, 0.50, font_name="SimSun", size_pt=13, color=C_MUTED)
    add_textbox(s11p, "B3 降额 -25% + 9G：盲目牵引 B3 升至 35.61°C (54.7s)\n本系统 prio=320：A2 33.32°C / B3 32.84°C (双柜 0.0s 越限, PUE 1.292)", 6.50, 1.55, 6.15, 1.35, font_name="SimSun", size_pt=16, bold=True, color=C_TEAL)
    add_textbox(s11p, "A2 风量暗降 -8%（在线自校准对照）：\n• 3.0G：静模误估 33.31°C → 自校准辨识 -8.0% 准确预测 34.12°C，峰值压至 33.61°C\n• 9.0G：仍越线 0.3s (34.00°C) 由硬联锁压回（零越限仅在标称精度内成立）\n• 26 组 OAT 扫描：稳态合规 25/26 · 峰值零越限 23/26 · 3–3.5G 分级 17/26", 6.50, 3.10, 6.15, 3.40, font_name="SimSun", size_pt=15, color=C_INK)
    add_textbox(s11p, "A1", 12.10, 6.80, 0.56, 0.33, font_name="SimSun", size_pt=14, color=C_MUTED, align=PP_ALIGN.RIGHT)

    s12p = prs.slides.add_slide(blank_layout)
    s12p.background.fill.solid()
    s12p.background.fill.fore_color.rgb = RGBColor(0xF8, 0xFA, 0xFC)
    add_textbox(s12p, "备用页 A2", 0.67, 0.36, 10.94, 0.30, font_name="SimSun", size_pt=14, bold=True, color=C_TEAL)
    add_textbox(s12p, "权威文献依据、三条诚实边界与五维选型权衡", 0.67, 0.72, 11.98, 0.62, font_name="SimSun", size_pt=28, bold=True, color=C_INK)
    add_textbox(s12p, "文献与行业对标：NDSS'18 Gao（热攻击）· IEEE COMST'16 Zhang, W. & Uptime Institute（网-热割裂）· Poseidon TABLE I / RFC 8955（边界清洗）· Forward Networks/IRTF NDT/Batfish(NSDI'15) 与 Cadence Reality DC(6SigmaDCX) 两条数字孪生工具链互不跨界", 0.67, 1.50, 11.98, 0.92, font_name="SimSun", size_pt=13.5, bold=True, color=C_INK)
    add_textbox(s12p, "三条诚实边界：① 残余越 33.8°C 为模型推演（ToR 10G 归一化刻度），无现网物理热实测；② 无年度频次统计；③ 商用可编程二次开发。", 0.67, 2.48, 11.98, 0.85, font_name="SimSun", size_pt=14.5, color=C_WARN)
    add_textbox(s12p, "五维选型权衡：\n1. 物理白盒+自校准 (0.89 ms) vs CFD/黑盒（太慢/缺样本）\n2. 主动 8 级 OpenFlow+双引擎 vs 反应式 Ryu/ASIC（仿真全量验 8 级，0x3ed 待 VM 实测）\n3. 单协议 10 Hz 同核 vs CMDB 拼接（防漂移）\n4. Web PBR + 离线扫码 iPad vs Unity/UE（零安装进冷通道）\n5. 8 机柜最小完备拓扑（2 Spine + 2 Host/柜 + B3）", 0.67, 3.45, 11.98, 3.20, font_name="SimSun", size_pt=15.5, color=C_INK)
    add_textbox(s12p, "A2", 12.10, 6.80, 0.56, 0.33, font_name="SimSun", size_pt=14, color=C_MUTED, align=PP_ALIGN.RIGHT)

    prs.save(str(path))
    print("Updated", path, f"({len(prs.slides)} slides)")


def main() -> None:
    update_full_deck()
    update_projection_deck()


if __name__ == "__main__":
    main()
