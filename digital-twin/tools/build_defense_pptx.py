#!/usr/bin/env python3
"""Build the brand-new Ceramic-White 16:9 Defense PPTX ('8 Main + 3 Backup').

Generates:
  - /Users/kafka/Developer/Competitions/工创/校赛答辩PPT.pptx
"""
from __future__ import annotations

from pathlib import Path
from pptx import Presentation
from pptx.dml.color import RGBColor
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Inches, Pt

ROOT_DIR = Path(__file__).resolve().parents[2]
ASSETS = ROOT_DIR / "output" / "presentation" / "assets"
OUT_PPTX = ROOT_DIR / "校赛答辩PPT.pptx"

# Ceramic-White Light-Mode Design System
BG_CERAMIC = RGBColor(0xF8, 0xFA, 0xFC)
CARD_WHITE = RGBColor(0xFF, 0xFF, 0xFF)
CARD_SOFT = RGBColor(0xF1, 0xF5, 0xF9)
CARD_WARM = RGBColor(0xFF, 0xF7, 0xED)
CARD_TEAL = RGBColor(0xF0, 0xFD, 0xFA)
CARD_BLUE = RGBColor(0xEF, 0xF6, 0xFF)
CARD_RED = RGBColor(0xFE, 0xF2, 0xF2)
CARD_VIOLET = RGBColor(0xF5, 0xF3, 0xFF)

BORDER_SLATE = RGBColor(0xE2, 0xE8, 0xF0)
BORDER_BLUE = RGBColor(0xBA, 0xE6, 0xFD)
BORDER_TEAL = RGBColor(0x99, 0xF6, 0xE4)
BORDER_WARM = RGBColor(0xFE, 0xD7, 0xAA)
BORDER_RED = RGBColor(0xFE, 0xCA, 0xCA)
BORDER_VIOLET = RGBColor(0xDD, 0xD6, 0xFE)

INK_DARK = RGBColor(0x0F, 0x17, 0x2A)
INK_SLATE = RGBColor(0x47, 0x55, 0x69)
INK_MUTED = RGBColor(0x64, 0x74, 0x8B)

ACCENT_BLUE = RGBColor(0x02, 0x84, 0xC7)
ACCENT_TEAL = RGBColor(0x0D, 0x94, 0x88)
ACCENT_VIOLET = RGBColor(0x7C, 0x3A, 0xED)
ACCENT_AMBER = RGBColor(0xD9, 0x77, 0x06)
ACCENT_RED = RGBColor(0xDC, 0x26, 0x26)
NAVY_HDR = RGBColor(0x0F, 0x17, 0x2A)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)

FONT_CN = "PingFang SC"


def set_bg(slide, color: RGBColor = BG_CERAMIC) -> None:
    bg = slide.background
    fill = bg.fill
    fill.solid()
    fill.fore_color.rgb = color


def add_card(
    slide,
    x: float,
    y: float,
    w: float,
    h: float,
    fill: RGBColor = CARD_WHITE,
    border: RGBColor | None = BORDER_SLATE,
    rounded: bool = True,
    line_pt: float = 1.0,
):
    shape_type = 5 if rounded else 1
    sh = slide.shapes.add_shape(shape_type, Inches(x), Inches(y), Inches(w), Inches(h))
    sh.fill.solid()
    sh.fill.fore_color.rgb = fill
    if border is not None:
        sh.line.color.rgb = border
        sh.line.width = Pt(line_pt)
    else:
        sh.line.fill.background()
    return sh


def add_text(
    slide,
    text: str,
    x: float,
    y: float,
    w: float,
    h: float,
    size: float = 13.0,
    bold: bool = False,
    color: RGBColor = INK_DARK,
    align: PP_ALIGN = PP_ALIGN.LEFT,
    valign: MSO_ANCHOR = MSO_ANCHOR.TOP,
    font_name: str = FONT_CN,
):
    tb = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    tf = tb.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = valign
    tf.margin_left = Inches(0.04)
    tf.margin_right = Inches(0.04)
    tf.margin_top = Inches(0.02)
    tf.margin_bottom = Inches(0.02)
    lines = text.split("\n")
    for idx, line in enumerate(lines):
        p = tf.paragraphs[0] if idx == 0 else tf.add_paragraph()
        p.alignment = align
        p.space_after = Pt(2)
        run = p.add_run()
        run.text = line
        run.font.name = font_name
        run.font.size = Pt(size)
        run.font.bold = bold
        run.font.color.rgb = color
    return tb


def add_pill(
    slide,
    text: str,
    x: float,
    y: float,
    w: float,
    h: float = 0.30,
    fill: RGBColor = CARD_BLUE,
    border: RGBColor = BORDER_BLUE,
    fg: RGBColor = ACCENT_BLUE,
    size: float = 10.5,
) -> None:
    add_card(slide, x, y, w, h, fill=fill, border=border, rounded=True, line_pt=0.9)
    add_text(
        slide, text, x + 0.05, y + 0.01, w - 0.10, h - 0.02,
        size=size, bold=True, color=fg, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )


def add_header(slide, eyebrow: str, title: str, tag: str, page_label: str) -> None:
    # Subtle top accent bar
    add_card(slide, 0, 0, 13.333, 0.06, fill=ACCENT_BLUE, border=None, rounded=False)
    add_text(slide, eyebrow, 0.55, 0.18, 8.8, 0.24, size=10.0, bold=True, color=ACCENT_BLUE)
    add_text(slide, title, 0.55, 0.42, 9.6, 0.48, size=22.5, bold=True, color=INK_DARK)
    add_pill(slide, f"{page_label} · {tag}", 10.25, 0.28, 2.55, 0.34, fill=CARD_BLUE, border=BORDER_BLUE, fg=ACCENT_BLUE, size=10.0)


def add_picture_fit(slide, img_path: Path, x: float, y: float, max_w: float, max_h: float) -> None:
    from PIL import Image
    with Image.open(img_path) as im:
        iw, ih = im.size
    scale = min(max_w / iw, max_h / ih)
    w = iw * scale
    h = ih * scale
    px = x + (max_w - w) / 2.0
    py = y + (max_h - h) / 2.0
    slide.shapes.add_picture(str(img_path), Inches(px), Inches(py), Inches(w), Inches(h))


def style_table(
    table,
    headers: list[str],
    rows: list[list[str]],
    col_widths: list[float],
    header_size: float = 11.0,
    cell_size: float = 10.5,
    highlight_last: bool = False,
) -> None:
    for idx, cw in enumerate(col_widths):
        table.columns[idx].width = Inches(cw)
    for c_idx, h_text in enumerate(headers):
        cell = table.cell(0, c_idx)
        cell.fill.solid()
        cell.fill.fore_color.rgb = NAVY_HDR
        cell.vertical_anchor = MSO_ANCHOR.MIDDLE
        tf = cell.text_frame
        tf.word_wrap = True
        p = tf.paragraphs[0]
        p.alignment = PP_ALIGN.LEFT if c_idx == 0 else PP_ALIGN.CENTER
        r = p.add_run()
        r.text = h_text
        r.font.name = FONT_CN
        r.font.size = Pt(header_size)
        r.font.bold = True
        r.font.color.rgb = WHITE

    for r_idx, row_vals in enumerate(rows):
        is_best = highlight_last and (r_idx == len(rows) - 1)
        bg = CARD_TEAL if is_best else (CARD_WHITE if r_idx % 2 == 0 else CARD_SOFT)
        for c_idx, val in enumerate(row_vals):
            cell = table.cell(r_idx + 1, c_idx)
            cell.fill.solid()
            cell.fill.fore_color.rgb = bg
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            tf = cell.text_frame
            tf.word_wrap = True
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if c_idx == 0 else PP_ALIGN.CENTER
            r = p.add_run()
            r.text = val
            r.font.name = FONT_CN
            r.font.size = Pt(cell_size)
            r.font.bold = is_best or (c_idx == 0)
            if is_best:
                r.font.color.rgb = ACCENT_TEAL
            elif "35.61" in val or "54.4" in val or "54.3" in val or "84.29" in val or "99.3" in val or "35.72" in val:
                r.font.color.rgb = ACCENT_RED
            elif "34.39" in val or "33.98" in val or "0.2 s" in val:
                r.font.color.rgb = ACCENT_AMBER
            else:
                r.font.color.rgb = INK_DARK


def set_notes(slide, text: str) -> None:
    slide.notes_slide.notes_text_frame.text = text


def build_deck() -> None:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    blank = prs.slide_layouts[6]

    # =========================================================================
    # P1: 封面 · 让 SDN 控制器第一次“看得见机柜温度”
    # =========================================================================
    s1 = prs.slides.add_slide(blank)
    set_bg(s1)
    add_card(s1, 0, 0, 13.333, 0.08, fill=ACCENT_BLUE, border=None, rounded=False)
    add_pill(s1, "2027 工创赛 · 工程场景数字化赛道", 0.60, 0.45, 3.35, 0.34, fill=CARD_BLUE, border=BORDER_BLUE, fg=ACCENT_BLUE, size=10.5)
    add_text(
        s1,
        "让 SDN 控制器第一次\n“看得见机柜温度”",
        0.60, 0.98, 5.45, 1.45, size=31.0, bold=True, color=INK_DARK,
    )
    add_text(
        s1,
        "数字孪生 30s 反事实前瞻 + OpenFlow 1.3 双闭环弹性运维系统\nGB 50174 面对面冷热通道 · 10 Hz 物理孪生 · iPad 双端联动",
        0.60, 2.52, 5.45, 0.85, size=13.5, bold=False, color=INK_SLATE,
    )

    kpis = [
        ("0.0 s", "全工况热红线越限", "3G 省清洗 · 9G 零越限 · B3 降额防乒乓", ACCENT_TEAL, CARD_TEAL, BORDER_TEAL),
        ("100%", "轻载清洗资源节省", "3.0G 预演保持 Meter，不占稀缺清洗柜", ACCENT_BLUE, CARD_BLUE, BORDER_BLUE),
        ("24.4 ms", "OVS 规则实测下发", "8 级 OpenFlow 1.3 正交栈，VM 真机验证", ACCENT_VIOLET, CARD_VIOLET, BORDER_VIOLET),
    ]
    for idx, (num, lbl, sub, col, cbg, cbd) in enumerate(kpis):
        cy = 3.65 + idx * 1.12
        add_card(s1, 0.60, cy, 5.35, 0.96, fill=cbg, border=cbd)
        add_text(s1, num, 0.78, cy + 0.14, 1.55, 0.55, size=24.0, bold=True, color=col)
        add_text(s1, lbl, 2.38, cy + 0.14, 3.35, 0.30, size=14.0, bold=True, color=INK_DARK)
        add_text(s1, sub, 2.38, cy + 0.48, 3.35, 0.32, size=11.0, color=INK_SLATE)

    add_card(s1, 6.20, 0.45, 6.60, 6.45, fill=CARD_WHITE, border=BORDER_SLATE)
    add_picture_fit(s1, ASSETS / "crop_01_room.png", 6.32, 0.58, 6.36, 5.80)
    add_text(
        s1,
        "实机全景：面对面冷通道封闭 + 30s 物理前瞻 HUD + 42U 端口实时映射",
        6.32, 6.46, 6.36, 0.32, size=11.0, bold=True, color=INK_SLATE, align=PP_ALIGN.CENTER,
    )
    set_notes(s1, "【0:00–0:25 破题】各位评委好！我们做的是面向数据中心东西向安全的数字孪生弹性运维系统。核心一句话：让原本只看丢包和端口的 SDN 控制器，第一次通过 30 秒物理热前瞻“看得见机柜温度”，做到轻载省清洗、重载零越限、清洗柜受限时还能防热乒乓。")

    # =========================================================================
    # P2: 行业痛点 · 现行大厂 DCN 的三大跨域盲区
    # =========================================================================
    s2 = prs.slides.add_slide(blank)
    set_bg(s2)
    add_header(s2, "INDUSTRY GAPS · 评分锚点：创新性 20%", "对标现行商用 SDN + DCIM（CloudFabric / ACI）：三大跨域盲区", "痛点对比", "P2")

    pains = [
        ("盲区 1 · 网-热脱节", "只管链路丢包，不管机柜发烧",
         "现行 SDN 控制器只看端口速率/丢包；DCIM 动环只做告警抄表。\n9G DDoS 下纯限流把丢包压到 1.32%，Rack-A2 仍飙至 34.39°C 越红线。",
         "对照：本系统将机柜显热物理态接入 OpenFlow 决策环", ACCENT_RED, CARD_RED, BORDER_RED),
        ("盲区 2 · 事后救火与热乒乓", "“贴温度计”无法预判迁移后果",
         "被动阈值必须先冲破 33.8°C 才动作；若清洗柜 B3 散热降额 -25%，\n盲目牵引会把过热甩给 B3，引发 A2 ↔ B3 来回振荡 54.3 s。",
         "对照：本系统 ~1 ms 完成 30s 三策略反事实推演", ACCENT_AMBER, CARD_WARM, BORDER_WARM),
        ("盲区 3 · 逻辑-物理定位断层", "有告警难落地，排障靠“盲猜机位”",
         "横向扫描告警只报 IP，运维人员仍需手工查表对照物理机位；\n且粗粒度封禁极易误伤同机柜正常业务主机。",
         "对照：42U 精确端口映射 + 3D 一键定位 + 0% 误伤微隔离", ACCENT_BLUE, CARD_BLUE, BORDER_BLUE),
    ]
    for i, (tag, head, body, fix, col, bg, bd) in enumerate(pains):
        cx = 0.55 + i * 4.15
        add_card(s2, cx, 1.12, 3.92, 4.75, fill=CARD_WHITE, border=BORDER_SLATE)
        add_pill(s2, tag, cx + 0.20, 1.32, 2.05, 0.30, fill=bg, border=bd, fg=col, size=10.5)
        add_text(s2, head, cx + 0.20, 1.76, 3.52, 0.55, size=16.5, bold=True, color=INK_DARK)
        add_text(s2, body, cx + 0.20, 2.42, 3.52, 2.15, size=12.5, color=INK_SLATE)
        add_card(s2, cx + 0.18, 4.82, 3.56, 0.85, fill=CARD_TEAL, border=BORDER_TEAL)
        add_text(s2, fix, cx + 0.28, 4.92, 3.36, 0.65, size=11.5, bold=True, color=ACCENT_TEAL, valign=MSO_ANCHOR.MIDDLE)

    add_card(s2, 0.55, 6.08, 12.23, 0.92, fill=CARD_SOFT, border=BORDER_SLATE)
    add_text(
        s2,
        "学术文献背书：Gao et al. (NDSS 2018) 证实恶意负载可诱发局部热攻击并波及邻近机柜；Gao et al. (SIGMETRICS 2017) 与 Islam et al. (CCS 2017/2018) 揭示了数据中心功率/热耦合风险；现有研究多停留在分钟级潮汐调度，尚未与毫秒级 OpenFlow 抗 D 联动。",
        0.75, 6.18, 11.83, 0.72, size=11.5, color=INK_SLATE, valign=MSO_ANCHOR.MIDDLE,
    )
    set_notes(s2, "【0:25–1:10 痛点】我们不拿老式传统网络当靶子，而是直接对标华为 CloudFabric、思科 ACI 这类现行主流大厂架构。工业界早已成熟解决了‘流量怎么拦’，但架构上存在三大跨域盲区：第一网热脱节；第二被动温度计在清洗柜降额时会引发热乒乓；第三逻辑 IP 与 42U 物理端口断层。")

    # =========================================================================
    # P3: 系统架构 · 物理—孪生—控制三域闭环与双引擎架构
    # =========================================================================
    s3 = prs.slides.add_slide(blank)
    set_bg(s3)
    add_header(s3, "SYSTEM ARCHITECTURE · 评分锚点：工程专业性 20%", "物理—孪生—控制三域闭环与双引擎技术选型", "系统架构", "P3")

    tiers = [
        ("表示与交互层 · 10 Hz 双端同步",
         "React + Three.js 面对面冷热通道 3D  |  30s 前瞻曲线 HUD  |  iPad 移动控制台 (/pad)",
         "双视角巡检（全景 + 第一人称冷通道漫游）、扫码直连、实时同步无需切屏", ACCENT_BLUE, CARD_BLUE, BORDER_BLUE),
        ("物理孪生与前瞻决策层 · ~1 ms",
         "第一性原理显热热力学内核 (10 Hz)  +  在线热导自校准 (Ĝth)  +  三策略反事实预演",
         "0.4s 识别负载梯度，~1 ms 并行推演未来 30s 温度，兼顾硬联锁兜底", ACCENT_VIOLET, CARD_VIOLET, BORDER_VIOLET),
        ("控制与底层转发层 · 确定性流表",
         "Python 10 Hz 仿真引擎  ⟷  一键热切换  ⟷  Ubuntu 24.04 Mininet + OVS 3.3.9 (OpenFlow 1.3)",
         "8 级优先级正交栈 (prio=400>320>300>200)，真机 24.4 ms 规则下发", ACCENT_TEAL, CARD_TEAL, BORDER_TEAL),
    ]
    for idx, (t_title, t_main, t_sub, col, bg, bd) in enumerate(tiers):
        ty = 1.15 + idx * 1.38
        add_card(s3, 0.55, ty, 7.65, 1.16, fill=CARD_WHITE, border=bd, line_pt=1.3)
        add_card(s3, 0.55, ty, 0.14, 1.16, fill=col, border=None, rounded=False)
        add_text(s3, t_title, 0.85, ty + 0.10, 7.15, 0.28, size=12.0, bold=True, color=col)
        add_text(s3, t_main, 0.85, ty + 0.40, 7.15, 0.34, size=13.5, bold=True, color=INK_DARK)
        add_text(s3, t_sub, 0.85, ty + 0.78, 7.15, 0.28, size=11.0, color=INK_SLATE)

    add_card(s3, 8.45, 1.15, 4.33, 3.92, fill=CARD_SOFT, border=BORDER_SLATE)
    add_text(s3, "技术选型工程依据", 8.68, 1.32, 3.85, 0.35, size=15.0, bold=True, color=INK_DARK)
    choices = [
        ("为什么不用 CFD 仿真？", "CFD 单次求解需分钟级，无法支撑 10 Hz 在线闭环；一阶集总模型实现 1 ms 级 30s 前瞻。"),
        ("为什么用标准 OpenFlow 1.3？", "零私有厂商绑定，8 级流表优先级在 OVS 3.3.9 真机可直接验证与复现。"),
        ("为什么做双引擎热切换？", "既能在 Ubuntu VM 跑真实 Mininet 数据面，又能在考场无 VM 时秒切 Python 仿真兜底。"),
        ("为什么做 100% 离线栈？", "Three.js / ECharts / 字体全本地打包，考场断网环境零报错秒开。"),
    ]
    for j, (q, a) in enumerate(choices):
        qy = 1.78 + j * 0.80
        add_text(s3, f"▸ {q}", 8.68, qy, 3.88, 0.26, size=11.5, bold=True, color=ACCENT_BLUE)
        add_text(s3, a, 8.82, qy + 0.25, 3.74, 0.48, size=10.5, color=INK_SLATE)

    add_card(s3, 0.55, 5.32, 12.23, 1.68, fill=CARD_WHITE, border=BORDER_SLATE)
    add_text(s3, "全栈统一协议 dcn-twin/1.0（单机零依赖、WebSocket 10 Hz 广播、双端视图镜像同步）", 0.78, 5.46, 11.75, 0.32, size=13.5, bold=True, color=INK_DARK)
    flow_boxes = [
        ("1. 采集遥测", "10 Hz 端口速率/丢包\n与机柜功耗/温度"),
        ("2. 在线自校准", "无攻击窗口 5s 辨识\n真实热导 Ĝth 漂移"),
        ("3. 反事实推演", "~1 ms 并行滚动 30s\nMeter / Scrub / Hybrid"),
        ("4. 确定性下发", "OpenFlow 优先级栈\n规则下发 + 硬联锁兜底"),
    ]
    for k, (ft, fd) in enumerate(flow_boxes):
        bx = 0.78 + k * 2.98
        add_card(s3, bx, 5.88, 2.76, 0.94, fill=CARD_BLUE, border=BORDER_BLUE)
        add_text(s3, ft, bx + 0.12, 5.95, 2.52, 0.26, size=12.0, bold=True, color=ACCENT_BLUE)
        add_text(s3, fd, bx + 0.12, 6.24, 2.52, 0.50, size=10.5, color=INK_SLATE)
    set_notes(s3, "【1:10–1:55 架构与选型】整个系统采用三层闭环架构：上层是 3D 与 iPad 双端交互；中层是 10 Hz 热力学数字孪生与 1 毫秒前瞻决策；底层支持 Python 仿真与真实 Ubuntu VM Mininet 一键热切换。选型上刻意放弃笨重的离线 CFD，采用一阶显热模型，才换来 1 毫秒级在线推演能力。")

    # =========================================================================
    # P4: 核心机理 · 30s 反事实前瞻 + 在线自校准（三阶递进）
    # =========================================================================
    s4 = prs.slides.add_slide(blank)
    set_bg(s4)
    add_header(s4, "CORE MECHANISM · 评分锚点：工程专业性 20% + 创新性 20%", "第一性原理物理底座 + 30s 三阶递进前瞻决策", "核心机理", "P4")

    # Left: First-Principles Physics Base
    add_card(s4, 0.55, 1.12, 5.45, 5.88, fill=CARD_WHITE, border=BORDER_SLATE)
    add_text(s4, "拒绝拍脑袋系数：第一性原理物理底座", 0.78, 1.28, 5.00, 0.34, size=15.0, bold=True, color=INK_DARK)
    eqs = [
        ("热力学第一定律显热传热（ASHRAE TC 9.9）",
         "T_out = T_in + P_rack / G_th  (T_in = 24.0°C)\nG_th = ρ·c_p·V̇ = 1.18×1.005×0.124 = 0.1471 kW/K"),
        ("服务器 + ToR 功耗曲线（硬件实测手册）",
         "P_srv = 0.251 + 0.499·min(1, G/2.5) kW  (Dell R760)\nP_tor = 0.375 + 0.225·min(1, G/10) kW  (Cisco 93180)"),
        ("清洗功耗与制冷 PUE（Poseidon & Moore'05）",
         "P_B3 = 0.600 + 0.0125·G_clean + P_tor(G_clean)\nCOP(T_sup) = 0.0068T² + 0.0008T + 0.458 → PUE"),
        ("在线热导自校准（解决静态模型失配）",
         "空载 5s 内由实时 P_rack/(T_out−T_in) 递归修正 Ĝth，\n自动辨识 -8% / -25% 风道降额并消除预测漂移"),
    ]
    for idx, (et, eb) in enumerate(eqs):
        ey = 1.72 + idx * 1.26
        add_card(s4, 0.75, ey, 5.05, 1.12, fill=CARD_SOFT, border=BORDER_SLATE)
        add_text(s4, et, 0.90, ey + 0.08, 4.75, 0.26, size=11.5, bold=True, color=ACCENT_BLUE)
        add_text(s4, eb, 0.90, ey + 0.36, 4.75, 0.68, size=10.8, color=INK_DARK)

    # Right: Three-Tier Progression + Anti-PingPong Visual
    add_card(s4, 6.20, 1.12, 6.58, 3.05, fill=CARD_WHITE, border=BORDER_SLATE)
    add_text(s4, "前瞻引擎的三阶递进作用（0.4s 启动 · 30s 反事实推演）", 6.42, 1.26, 6.15, 0.32, size=14.5, bold=True, color=INK_DARK)
    tiers_p4 = [
        ("① 轻载 3G · 敢省资源", "预演 Meter 稳态 33.5°C < 33.8°C\n→ 保持本地限流，省清洗 100%", ACCENT_TEAL, CARD_TEAL, BORDER_TEAL),
        ("② 重载 9G · 抢先无损", "预演 Meter 将越线 34.3°C（此刻才 33.2°C）\n→ 0.4s 抢先牵引 B3，0% 丢包 0s 越限", ACCENT_VIOLET, CARD_VIOLET, BORDER_VIOLET),
        ("③ B3 降额 -25% · 阻断乒乓", "预演迁 B3 将飙至 35.6°C（热乒乓！）\n→ 当场拒迁，切 prio=320 上游削峰保双柜", ACCENT_BLUE, CARD_BLUE, BORDER_BLUE),
    ]
    for k, (tt, tb, col, bg, bd) in enumerate(tiers_p4):
        ty = 1.66 + k * 0.80
        add_card(s4, 6.42, ty, 6.14, 0.70, fill=bg, border=bd)
        add_text(s4, tt, 6.56, ty + 0.05, 2.35, 0.58, size=11.5, bold=True, color=col, valign=MSO_ANCHOR.MIDDLE)
        add_text(s4, tb, 8.95, ty + 0.05, 3.50, 0.58, size=10.8, color=INK_DARK, valign=MSO_ANCHOR.MIDDLE)

    add_card(s4, 6.20, 4.30, 6.58, 2.70, fill=CARD_WHITE, border=BORDER_SLATE)
    add_picture_fit(s4, ASSETS / "crop_05_pingpong.png", 6.32, 4.38, 4.20, 2.54)
    add_text(
        s4,
        "实机三策略同屏对比：\n• 红虚线：Meter 越线 (34.2°C)\n• 橙虚线：迁 B3 烧至 35.6°C\n• 青实线：prio=320 稳在 33.2°C\n• 在线校准：B3 -25.0%",
        10.58, 4.48, 2.08, 2.35, size=10.8, bold=True, color=INK_DARK, valign=MSO_ANCHOR.MIDDLE,
    )
    set_notes(s4, "【1:55–2:50 核心机理】所有温度和功耗都不是拍脑袋写的，全部出自 ASHRAE TC 9.9、Dell R760 SPECpower、Cisco 93180 手册、NDSS'20 Poseidon 和 Moore 2005。基于这个底座，前瞻引擎走出三阶递进决策：3G 轻载敢省清洗；9G 重载抢在发烫前迁往健康的 B3 保 0% 丢包；一旦 B3 散热降额 -25%，前瞻在 1 毫秒内识破热乒乓，切到核心层 prio=320 削峰。")

    # =========================================================================
    # P5: 现场实机演示指引 · 真实冷热通道 3D + iPad 双端联动
    # =========================================================================
    s5 = prs.slides.add_slide(blank)
    set_bg(s5)
    add_header(s5, "LIVE DEMO · 评分锚点：交互体验 30%（最高权重单项）", "现场 90 秒实操：GB 50174 冷热通道 3D + 一键 A/B 对照 + iPad 联动", "交互演示", "P5")

    shots = [
        ("① 面对面冷热通道 + 30s 前瞻 HUD", ASSETS / "crop_01_room.png", "A/B 排面对面进冷风、背面排热；一键剧本串联 6 分钟演示"),
        ("② 现场一键 A/B 对照（被动 ↔ 前瞻）", ASSETS / "crop_05_pingpong.png", "点「被动温度计对照」看 A2↔B3 振荡；切回「前瞻 ON」瞬压绿"),
        ("③ 评委手持 iPad 操控大屏 (/pad)", ASSETS / "pad_04.png", "大屏/iPad 视角与策略毫秒镜像，8 机柜矩阵点选直聚焦"),
    ]
    for i, (st, img, cap) in enumerate(shots):
        sx = 0.55 + i * 4.15
        add_card(s5, sx, 1.12, 3.92, 4.78, fill=CARD_WHITE, border=BORDER_SLATE)
        add_text(s5, st, sx + 0.16, 1.24, 3.60, 0.34, size=12.5, bold=True, color=ACCENT_BLUE)
        add_picture_fit(s5, img, sx + 0.16, 1.66, 3.60, 3.45)
        add_text(s5, cap, sx + 0.16, 5.20, 3.60, 0.58, size=11.0, color=INK_SLATE)

    add_card(s5, 0.55, 6.06, 12.23, 0.94, fill=CARD_BLUE, border=BORDER_BLUE)
    add_text(
        s5,
        "现场演示剧本（切出桌面实操 90 秒）：① 点「1. 轻载 3G」看 Meter 收敛省清洗 100% → ② 点「2. 重载 9G」看 0.4s 抢先零越限牵引 → ③ 点「5. 防热乒乓 (B3降额)」并切换「被动温度计对照」，直观对比 A2↔B3 振荡红警 vs prio=320 双柜变绿 → ④ iPad 点击「3. 微隔离」查 42U 端口 DROP。",
        0.75, 6.14, 11.83, 0.78, size=12.0, bold=True, color=INK_DARK, valign=MSO_ANCHOR.MIDDLE,
    )
    set_notes(s5, "【2:50–4:20 现场实操】接下来切到大屏和 iPad 做 90 秒实操：大家可以看到我们严格按 GB 50174 做了面对面封闭冷通道，左上角实时画出未来 30 秒三条温度曲线。最震撼的是剧本 5：切到被动温度计对照，机房 A2 和 B3 会直接来回振荡报警；切回孪生前瞻 ON，1 秒内切 prio=320 双柜压绿。")

    # =========================================================================
    # P6: 消融实证 · 60 秒五方案量化对比
    # =========================================================================
    s6 = prs.slides.add_slide(blank)
    set_bg(s6)
    add_header(s6, "EMPIRICAL RESULTS I · 评分锚点：方案成效 10%", "60 秒五方案消融对比：唯一全工况零越限、省清洗、防热乒乓", "消融实证", "P6")

    # Left column: Thermal shot + Overshoot bars
    add_card(s6, 0.55, 1.12, 4.45, 5.88, fill=CARD_WHITE, border=BORDER_SLATE)
    add_text(s6, "3D 体积热羽流实景（无策略 35.7°C）", 0.73, 1.24, 4.10, 0.30, size=13.0, bold=True, color=ACCENT_RED)
    add_picture_fit(s6, ASSETS / "crop_02_thermal.png", 0.73, 1.60, 4.10, 2.75)

    add_card(s6, 0.73, 4.48, 4.10, 2.34, fill=CARD_SOFT, border=BORDER_SLATE)
    add_text(s6, "超温时长对比（为何“贴温度计”不行？）", 0.88, 4.56, 3.80, 0.28, size=12.0, bold=True, color=INK_DARK)
    bars = [
        ("无策略 / 纯 Meter (9G)", "54.5 s / 54.2 s", 1.00, ACCENT_RED),
        ("静态 / 被动温度计 (B3降额)", "35.61°C · 54.3 s", 0.99, ACCENT_AMBER),
        ("本系统孪生前瞻 ★ (全工况)", "0.0 s 零越限", 0.04, ACCENT_TEAL),
    ]
    for b_idx, (bl, bv, ratio, bcol) in enumerate(bars):
        by = 4.94 + b_idx * 0.60
        add_text(s6, bl, 0.88, by, 2.40, 0.24, size=10.5, bold=True, color=bcol)
        add_text(s6, bv, 2.95, by, 1.75, 0.24, size=10.5, bold=True, color=bcol, align=PP_ALIGN.RIGHT)
        add_card(s6, 0.88, by + 0.28, 3.80, 0.14, fill=BORDER_SLATE, border=None)
        add_card(s6, 0.88, by + 0.28, max(0.14, 3.80 * ratio), 0.14, fill=bcol, border=None)

    # Right column: 5-Arm Table + Footnote + Power/Energy Card
    add_card(s6, 5.18, 1.12, 7.60, 4.02, fill=CARD_WHITE, border=BORDER_SLATE)
    tbl_shape = s6.shapes.add_table(6, 5, Inches(5.32), Inches(1.26), Inches(7.32), Inches(2.92))
    style_table(
        tbl_shape.table,
        ["对比方案 (10 Hz)", "9G 丢包", "9G 正常峰值 / 超温", "B3 降额(-25%) 峰值 / 超温", "3G 清洗占用"],
        [
            ["1. 无策略基线", "84.29%", "35.72°C / 54.5 s", "35.72°C / 54.5 s", "0.0%"],
            ["2. 纯 Meter (1.52G)", "1.32%", "34.39°C / 54.2 s", "34.39°C / 54.2 s", "0.0%"],
            ["3. 静态常开清洗", "0.00%", "33.20°C / 0.0 s", "35.61°C (B3) / 54.4 s", "99.3% 浪费"],
            ["4. 公平被动温度计", "0.00%", "33.98°C / 0.2 s*", "35.61°C (热乒乓) / 54.3 s", "0.0%"],
            ["5. 孪生前瞻闭环 ★", "0.00%", "33.20°C / 0.0 s", "33.43°C (协同) / 0.0 s", "0.0% 按需"],
        ],
        [1.72, 0.85, 1.55, 2.05, 1.15],
        header_size=10.2,
        cell_size=10.0,
        highlight_last=True,
    )
    add_text(
        s6,
        "*注：第 4 组采用无传感延迟的 10 Hz 理想温度计且热惯性压缩 100×（0.2 s ≈ 真实机房 ~20 s 越限暴露）；真正拉出代差的是 B3 降额(-25%)——被动温度计因无反事实推演必然引发 54.3 s 热乒乓，本系统实现双柜 0.0 s 零越限。",
        5.32, 4.26, 7.32, 0.78, size=10.2, color=INK_SLATE,
    )

    add_card(s6, 5.18, 5.26, 7.60, 0.84, fill=CARD_WARM, border=BORDER_WARM)
    add_text(
        s6,
        "节能与能效实证（9G 稳态）：Rack-A2 功耗由 1.51 kW 降至 1.18 kW (-21.9%) · 全机房 PUE 1.311 → 1.281；B3 降额下启 prio=320 后双柜稳在 33.32°C / 32.84°C（PUE 1.292，4.5% 可控降级）。",
        5.36, 5.34, 7.24, 0.68, size=11.0, bold=True, color=RGBColor(0x9A, 0x34, 0x12), valign=MSO_ANCHOR.MIDDLE,
    )

    add_card(s6, 5.18, 6.22, 7.60, 0.78, fill=CARD_SOFT, border=BORDER_SLATE)
    add_text(
        s6,
        "能量守恒与边界：9G 牵引后 B3 真实升温至 32.71°C（符合显热守恒）；3G 余量 0.17°C（分界 3–3.5G）；26 组 OAT 扫描 25/26 稳态合规、23/26 峰值零越限。",
        5.36, 6.30, 7.24, 0.62, size=10.8, color=INK_SLATE, valign=MSO_ANCHOR.MIDDLE,
    )
    set_notes(s6, "【4:20–5:00 消融实证】这张表直接回答“为什么贴温度计不行”：我们没有给第 4 组加任何人为延迟，10 Hz 理想温度计下正常 9G 虽然只超温 0.2 秒（对应真实机房约 20 秒），但一旦遇到 B3 降额 25%，静态清洗和被动温度计都会在 B3 烧出 35.61°C、持续超温 54 秒；只有本系统全工况 0.0 秒零越限，同时轻载 3G 省下 100% 清洗资源。")

    # =========================================================================
    # P7: 真机验证 · 8 级 OpenFlow 1.3 正交栈 + Ubuntu VM 实测
    # =========================================================================
    s7 = prs.slides.add_slide(blank)
    set_bg(s7)
    add_header(s7, "EMPIRICAL RESULTS II · 评分锚点：工程专业性 20% + 方案成效 10%", "8 级 OpenFlow 1.3 正交栈 + Ubuntu 24.04 VM 真机实测", "真机验证", "P7")

    add_card(s7, 0.55, 1.12, 5.35, 5.88, fill=CARD_WHITE, border=BORDER_SLATE)
    add_text(s7, "8 级 OpenFlow 1.3 确定性流表优先级栈", 0.78, 1.26, 4.90, 0.34, size=14.5, bold=True, color=INK_DARK)
    stack = [
        ("P=400 (0x3eb)", "端口微隔离 DROP", "最高安全红线，精准封禁失陷端口", ACCENT_RED, CARD_RED, BORDER_RED),
        ("P=320 (0x3ed)", "防热乒乓上游削峰", "压在 300 之上，叫停盲目迁向过热 B3", ACCENT_VIOLET, CARD_VIOLET, BORDER_VIOLET),
        ("P=300 (0x3e9)", "DDoS 热前瞻清洗牵引", "无损引流至 B3 清洗（0% 丢包）", ACCENT_BLUE, CARD_BLUE, BORDER_BLUE),
        ("P=200 (0x3ea)", "自适应 Meter 限流", "轻载 3G 收敛至 1.52G，省清洗 100%", ACCENT_TEAL, CARD_TEAL, BORDER_TEAL),
        ("P=20 / 15 / 10 / 0", "基础直连 / Spine-2 备路 / 上联 / Table-Miss", "15 夹在 20/10 间实现确定性倒换", INK_SLATE, CARD_SOFT, BORDER_SLATE),
    ]
    for k, (pr, nm, ds, col, bg, bd) in enumerate(stack):
        sy = 1.72 + k * 1.02
        add_card(s7, 0.75, sy, 4.95, 0.88, fill=bg, border=bd)
        add_text(s7, f"{pr}  ·  {nm}", 0.90, sy + 0.08, 4.65, 0.30, size=12.0, bold=True, color=col)
        add_text(s7, ds, 0.90, sy + 0.42, 4.65, 0.34, size=10.8, color=INK_SLATE)

    add_card(s7, 6.12, 1.12, 6.66, 5.88, fill=CARD_WHITE, border=BORDER_SLATE)
    add_text(s7, "Ubuntu 24.04 + OVS 3.3.9 真机实测结果", 6.35, 1.26, 6.20, 0.34, size=14.5, bold=True, color=INK_DARK)
    tbl7 = s7.shapes.add_table(7, 5, Inches(6.32), Inches(1.72), Inches(6.26), Inches(3.75))
    style_table(
        tbl7.table,
        ["实验阶段", "下发规则（实测命中）", "h1→h3 RTT", "业务/扫描丢包", "h4 对照"],
        [
            ["正常基线", "cookie=0x10", "4.21 ms", "0.0% / 0.0%", "0.0%"],
            ["DDoS 3/6/15G", "border → h3 洪泛", "44.55 ms", "66.7% / 100%", "0.0%"],
            ["清洗牵引 ★", "prio=300 (10,644 pkts)", "3.67 ms", "0.0% 恢复", "0.0%"],
            ["端口微隔离 ★", "prio=400 (77 pkts)", "—", "h3→h5 100% 拦截", "0.0%"],
            ["Spine-1 断链", "sp1 全端口 down", "—", "100.0% 中断", "—"],
            ["Spine-2 重路由 ★", "prio=15 (12 pkts)", "4.24 ms", "0.0% 恢复", "0.0%"],
        ],
        [1.30, 1.80, 0.95, 1.36, 0.85],
        header_size=10.2,
        cell_size=10.0,
        highlight_last=False,
    )
    add_card(s7, 6.32, 5.64, 6.26, 1.18, fill=CARD_SOFT, border=BORDER_SLATE)
    add_text(
        s7,
        "实测口径说明：\n• OVS 规则下发实测耗时 24.4 ms（4.24 ms 业务恢复）；无损增量复位保留 0x10 消除 30% 瞬断。\n• VM 侧验证了真实流表转发、边界入端口 OVS 限速及微隔离零误伤；热力学前瞻闭环由镜像孪生内核驱动。",
        6.46, 5.72, 5.98, 1.02, size=10.5, color=INK_SLATE, valign=MSO_ANCHOR.MIDDLE,
    )
    set_notes(s7, "【5:00–5:35 真机验证】为了证明不是纯前端动画，我们在 Ubuntu 24.04 + OVS 3.3.9 上搭了完整 Mininet 数据面，用 8 级优先级栈把微隔离 400、防热乒乓 320、清洗 300、限流 200 和重路由 15 完全正交隔开。实测清洗牵引命中 10,644 包、RTT 从 44.55 ms 降到 3.67 ms、丢包 0%，微隔离同柜 h4 零误伤。")

    # =========================================================================
    # P8: 工程边界与迭代路线（V1.0 → V2.0 → V3.0）
    # =========================================================================
    s8 = prs.slides.add_slide(blank)
    set_bg(s8)
    add_header(s8, "BOUNDARIES & ROADMAP · 评分锚点：答辩表现与迭代潜力 20%", "诚实工程边界声明与三阶段演进路线", "边界与演进", "P8")

    add_card(s8, 0.55, 1.12, 5.85, 4.78, fill=CARD_WHITE, border=BORDER_SLATE)
    add_text(s8, "4 项诚实工程边界（主动对标真实机房差距）", 0.78, 1.28, 5.40, 0.34, size=14.5, bold=True, color=INK_DARK)
    bounds = [
        ("1. 热模型粒度（集总 vs CFD）", "当前采用单机柜一阶显热方程（τ 压缩 100× 便于演示），未含跨机柜气流串扰与 CRAC 动态耦合。"),
        ("2. 检测器输入（注入工况驱动）", "当前异常检测读取自注入状态驱动的模拟端口计数，未在真实流量下评估误报率（FPR/ROC）。"),
        ("3. 真机验证范围（流表层 vs 传感层）", "Ubuntu VM 实测了 10M/50M 缩比带宽下的 OpenFlow 规则与丢包/延迟；无实体硬件温度传感器接入。"),
        ("4. 关键系数敏感度", "3G/9G 分界区间在 3–3.5G，26 组单因子扫描中有 17 组保持分级，依赖模型标定精度。"),
    ]
    for idx, (bt, bd) in enumerate(bounds):
        by = 1.74 + idx * 1.00
        add_card(s8, 0.75, by, 5.45, 0.88, fill=CARD_SOFT, border=BORDER_SLATE)
        add_text(s8, bt, 0.90, by + 0.08, 5.15, 0.26, size=11.5, bold=True, color=ACCENT_AMBER)
        add_text(s8, bd, 0.90, by + 0.36, 5.15, 0.46, size=10.5, color=INK_SLATE)

    add_card(s8, 6.62, 1.12, 6.16, 4.78, fill=CARD_WHITE, border=BORDER_SLATE)
    add_text(s8, "三阶段工程演进路线", 6.85, 1.28, 5.70, 0.34, size=14.5, bold=True, color=INK_DARK)
    roadmap = [
        ("V1.0 · 校赛阶段（已完成）", "10 Hz 物理孪生 + 30s 三策略前瞻 + 在线 Ĝth 自校准 + Mininet 真机 + 双端 3D/iPad 闭环", ACCENT_TEAL, CARD_TEAL, BORDER_TEAL),
        ("V2.0 · 省赛扩展", "接入真实服务器 IPMI / Redfish 温感遥测、eBPF/sFlow 真实异常检测器与多机柜热耦合矩阵", ACCENT_BLUE, CARD_BLUE, BORDER_BLUE),
        ("V3.0 · 算力中心落地", "面向高密 AI 液冷训练机架（热惯性慢、清洗资源稀缺），联动 CRAC/CDU 冷量协同调度", ACCENT_VIOLET, CARD_VIOLET, BORDER_VIOLET),
    ]
    for idx, (rt, rd, col, bg, bd) in enumerate(roadmap):
        ry = 1.76 + idx * 1.32
        add_card(s8, 6.82, ry, 5.76, 1.14, fill=bg, border=bd)
        add_text(s8, rt, 6.98, ry + 0.12, 5.44, 0.30, size=13.0, bold=True, color=col)
        add_text(s8, rd, 6.98, ry + 0.48, 5.44, 0.56, size=11.5, color=INK_DARK)

    add_card(s8, 0.55, 6.06, 12.23, 0.94, fill=NAVY_HDR, border=None)
    add_text(
        s8,
        "总结：我们没有发明新的 DDoS 清洗原语，而是填补了商用 SDN 与动环 DCIM 之间“以热前瞻驱动转发升级与防热乒乓”的跨域空白。感谢各位评委！",
        0.78, 6.16, 11.77, 0.74, size=13.5, bold=True, color=WHITE, align=PP_ALIGN.CENTER, valign=MSO_ANCHOR.MIDDLE,
    )
    set_notes(s8, "【5:35–6:00 边界与总结】最后向评委坦诚汇报四项工程边界，我们非常清楚集总模型和真实机房的差距，这也是 V2.0 省赛接入 IPMI 实体传感与 eBPF 检测、V3.0 迈向高密 AI 液冷机柜的清晰路线。谢谢各位评委，请提问！")

    # =========================================================================
    # A1 (Backup): 参数溯源、26 组敏感度与 6 组失配
    # =========================================================================
    a1 = prs.slides.add_slide(blank)
    set_bg(a1)
    add_header(a1, "BACKUP A1 · 专治追问：参数从哪来？模型不准怎么办？", "物理参数文献溯源 + 26 组敏感度扫描 + Plant–Twin 失配验证", "备用 Q&A", "A1")

    add_card(a1, 0.55, 1.12, 6.10, 5.88, fill=CARD_WHITE, border=BORDER_SLATE)
    add_text(a1, "第一性原理参数溯源（全部可核对出处）", 0.76, 1.26, 5.70, 0.32, size=14.0, bold=True, color=INK_DARK)
    t_a1 = a1.shapes.add_table(6, 3, Inches(0.76), Inches(1.66), Inches(5.68), Inches(3.25))
    style_table(
        t_a1.table,
        ["物理量", "模型取值", "公开文献 / 硬件手册出处"],
        [
            ["空气物性与进风", "ρ=1.18, cp=1.005, T_in=24°C", "ASHRAE TC 9.9 数据中心热指南"],
            ["服务器功耗", "251 W 空载 – 750 W 满载", "Dell PowerEdge R760 SPECpower"],
            ["ToR 交换机功耗", "375 W 典型 – 600 W 满载", "Cisco Nexus 93180YC-FX3 手册"],
            ["清洗设备功耗", "600 W + 12.5 W/Gbps", "Poseidon (NDSS 2020, Table I)"],
            ["CRAC COP 曲线", "0.0068T²+0.0008T+0.458", "Moore et al. (USENIX ATC 2005)"],
        ],
        [1.45, 2.00, 2.23],
        header_size=10.0, cell_size=9.8,
    )
    add_card(a1, 0.76, 5.08, 5.68, 1.72, fill=CARD_SOFT, border=BORDER_SLATE)
    add_text(
        a1,
        "26 组单因子 (OAT) 敏感度扫描结论：\n• 稳态热红线合规率：25 / 26 组；全程峰值零越限率：23 / 26 组\n• 仅极端欠风 (-15%/-8%) 与过快升温常数 (0.40s) 出现越线（已标出）\n• 3G 省清洗 / 9G 牵引分级：17 / 26 组保持分级，分界 3.0–3.5 Gbps",
        0.92, 5.18, 5.36, 1.52, size=10.8, color=INK_DARK, valign=MSO_ANCHOR.MIDDLE,
    )

    add_card(a1, 6.85, 1.12, 5.93, 5.88, fill=CARD_WHITE, border=BORDER_SLATE)
    add_text(a1, "Plant–Twin 失配验证与在线热导自校准 (Ĝth)", 7.06, 1.26, 5.50, 0.32, size=14.0, bold=True, color=INK_DARK)
    t_a1b = a1.shapes.add_table(7, 4, Inches(7.06), Inches(1.66), Inches(5.52), Inches(3.25))
    style_table(
        t_a1b.table,
        ["实体偏差 (Twin 标称)", "3G 策略 / 峰值", "9G 峰值 / 超温", "机制判定"],
        [
            ["无失配基线", "Meter / 33.63°C", "33.20°C / 0.0 s", "前瞻零越限"],
            ["实体风量 -8%", "保守清洗 / 33.62°C", "34.00°C / 0.3 s", "硬联锁兜底压回"],
            ["实体风量 +8%", "Meter / 32.92°C", "32.52°C / 0.0 s", "前瞻零越限"],
            ["服务器满载 +10%", "保守清洗 / 33.55°C", "33.58°C / 0.0 s", "前瞻零越限"],
            ["服务器满载 -10%", "Meter / 33.17°C", "32.82°C / 0.0 s", "前瞻零越限"],
            ["ToR 满载 +10%", "保守清洗 / 33.48°C", "33.39°C / 0.0 s", "前瞻零越限"],
        ],
        [1.50, 1.38, 1.34, 1.30],
        header_size=9.8, cell_size=9.6,
    )
    add_card(a1, 7.06, 5.08, 5.52, 1.72, fill=CARD_TEAL, border=BORDER_TEAL)
    add_text(
        a1,
        "在线自校准对照（A2 风量暗降 -8%）：\n• 静态标称 OFF：误判仅 33.31°C，低估温升风险\n• 在线校准 ON：空载 5s 内辨识漂移 -8.0%，准确预演至 34.12°C 并提前压低峰值（33.61°C, 0.0 s 越限）",
        7.22, 5.18, 5.20, 1.52, size=10.8, bold=True, color=ACCENT_TEAL, valign=MSO_ANCHOR.MIDDLE,
    )

    # =========================================================================
    # A2 (Backup): 商用与学术方案多维对标
    # =========================================================================
    a2 = prs.slides.add_slide(blank)
    set_bg(a2)
    add_header(a2, "BACKUP A2 · 专治追问：华为/思科/专业孪生难道做不到？", "与现行商用 SDN、数字孪生及学术方案的多维客观对标", "备用 Q&A", "A2")

    add_card(a2, 0.55, 1.15, 12.23, 4.45, fill=CARD_WHITE, border=BORDER_SLATE)
    t_a2 = a2.shapes.add_table(6, 6, Inches(0.72), Inches(1.30), Inches(11.88), Inches(4.10))
    style_table(
        t_a2.table,
        ["方案 / 架构", "控制域", "热感知闭环", "前瞻推演粒度", "防热乒乓能力", "诚实定位差异"],
        [
            ["华为 CloudFabric / 思科 ACI", "商用 SDN", "与 DCIM 分域，未见内置实时热驱动流表升级", "配置/意图校验", "需二次开发", "生产网稳定强，缺网-热原生闭环"],
            ["Forward Networks (Enterprise)", "商业网络数字孪生", "不建模机柜物理显热", "秒级可达性校验", "无", "侧重逻辑行为，不解热力学方程"],
            ["Cadence 6SigmaDCX", "商业 DCIM 热孪生", "不直接下发 OpenFlow", "分钟级离线 CFD", "无", "精度高但无法支撑 10 Hz 在线处置"],
            ["Thermal-Aware TE (学术界)", "热感知流量工程", "以冷却能效为目标", "分钟级潮汐调度", "少见对抗场景", "面向稳态节能，非高压 DDoS"],
            ["本系统（10 Hz 物理孪生闭环）★", "OpenFlow 1.3 + 热孪生", "实时显热态驱动策略升级", "~1 ms 30s 反事实推演", "prio=320 协同削峰", "聚焦跨域联动原型与可复现验证"],
        ],
        [2.45, 1.45, 2.25, 1.85, 1.65, 2.23],
        header_size=10.2, cell_size=9.8, highlight_last=True,
    )

    add_card(a2, 0.55, 5.78, 12.23, 1.22, fill=CARD_BLUE, border=BORDER_BLUE)
    add_text(
        a2,
        "答辩核心口径：商用 SDN 控制器具备可编程接口，客户完全可以二次开发一条温度触发脚本；我们的差异不是宣称“商用系统技术上做不到”，而是指出现行分域架构尚未产品化内置“以 30s 物理热前瞻决定是否清洗及防热乒乓”的闭环原语，并给出了轻量、可运行、可复现的验证原型。",
        0.78, 5.88, 11.77, 1.02, size=12.0, bold=True, color=INK_DARK, valign=MSO_ANCHOR.MIDDLE,
    )

    # =========================================================================
    # A3 (Backup): Mininet 真机流表与 42U 微隔离证据
    # =========================================================================
    a3 = prs.slides.add_slide(blank)
    set_bg(a3)
    add_header(a3, "BACKUP A3 · 专治追问：怎么证明不是纯前端动画？", "Ubuntu VM 真实 OpenFlow 1.3 流表与 42U 端口级微隔离实证", "备用 Q&A", "A3")

    add_card(a3, 0.55, 1.12, 7.35, 5.88, fill=CARD_WHITE, border=BORDER_SLATE)
    add_picture_fit(a3, ASSETS / "crop_03_42u.png", 0.68, 1.24, 7.09, 5.20)
    add_text(a3, "实机截图：X-Ray 透视 + Rack-A2 18U (host3) + 右侧 OVS 实时抓回的 prio=400 规则", 0.68, 6.52, 7.09, 0.34, size=11.0, bold=True, color=INK_SLATE, align=PP_ALIGN.CENTER)

    add_card(a3, 8.10, 1.12, 4.68, 5.88, fill=CARD_WHITE, border=BORDER_SLATE)
    add_text(a3, "OVS 3.3.9 核心 Cookie 规则实录", 8.30, 1.26, 4.30, 0.32, size=14.0, bold=True, color=INK_DARK)
    rules = [
        ("cookie=0x3eb · prio=400 (s2)", "ip,in_port=3,nw_src=10.0.2.3 → actions=drop\n实测命中 77 pkts，h3→h5 100% 阻断、h4 0% 误伤"),
        ("cookie=0x3ed · prio=320 (sp1/2)", "ip,nw_src=10.0.252.1,nw_dst=10.0.2.3 → 削峰\n联动边界 sp1/2-eth5 限速 2500 kbps，保双柜不烧毁"),
        ("cookie=0x3e9 · prio=300 (sp1/2)", "ip,nw_dst=10.0.2.3 → mod_nw_dst:10.0.253.1,out:6\n实测命中 10,644 pkts，RTT 44.55→3.67 ms (0% 丢包)"),
        ("cookie=0x3ea · prio=200 (s2)", "ip,nw_dst=10.0.2.3 + ingress_policing_rate\n轻载 3G 收敛至 1.52G，不占清洗机柜"),
        ("cookie=0x3ec · prio=15 (s1..4)", "ip → output:2 (Spine-2 备用路径)\nSpine-1 断链下发 24.4 ms，4.24 ms 业务恢复"),
    ]
    for idx, (rt, rb) in enumerate(rules):
        ry = 1.72 + idx * 1.02
        add_card(a3, 8.30, ry, 4.28, 0.90, fill=CARD_SOFT, border=BORDER_SLATE)
        add_text(a3, rt, 8.44, ry + 0.06, 4.00, 0.24, size=10.8, bold=True, color=ACCENT_BLUE)
        add_text(a3, rb, 8.44, ry + 0.32, 4.00, 0.52, size=9.8, color=INK_DARK)

    prs.save(str(OUT_PPTX))
    print(f"Saved {OUT_PPTX} ({len(prs.slides)} slides)")


if __name__ == "__main__":
    build_deck()
