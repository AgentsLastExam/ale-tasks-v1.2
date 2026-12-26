"""Reference solution: rebuild the NorthstarOS one-pager as an editable single-slide deck.

Reads the Task's inputs (metrics.csv, chart_data.csv, the replacement assets, the logo SVG),
builds the slide with python-pptx on the source image's grid (1530 x 2721 px, 3360 EMU per px),
keeps the copy the edit request leaves unchanged, applies the twelve edits with the brand
guide's palette and fonts (Georgia headings, Arial body), and saves output/edited_onepager.pptx.
solve.sh then exports the PNG with LibreOffice.

usage: build_onepager.py <task base dir> <out.pptx>
"""

from __future__ import annotations

import argparse
import csv
import shutil
import tempfile
from pathlib import Path

import fitz  # PyMuPDF
from lxml import etree
from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_MARKER_STYLE, XL_TICK_LABEL_POSITION, XL_TICK_MARK
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Emu, Pt

EMU_PER_PX = 3360
W_PX, H_PX = 1530, 2721
PX_PER_PT = 12700 / EMU_PER_PX

INK = RGBColor(0x0F, 0x17, 0x2A)
TEAL = RGBColor(0x14, 0xB8, 0xA6)
TEAL_DARK = RGBColor(0x0D, 0x94, 0x88)
MIST = RGBColor(0xE6, 0xFF, 0xFB)
SLATE = RGBColor(0x64, 0x74, 0x8B)
BORDER = RGBColor(0xDD, 0xE7, 0xEE)
PAGE = RGBColor(0xF5, 0xF8, 0xFB)
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
TEAL_LINE = RGBColor(0xA7, 0xE8, 0xE0)
HEAD = "Georgia"
BODY = "Arial"


def px(v: float) -> Emu:
    return Emu(int(round(v * EMU_PER_PX)))


def fpt(size_px: float) -> Pt:
    return Pt(round(size_px / PX_PER_PT, 1))


def rect(slide, x, y, w, h, fill=None, line=None, radius=None, line_px=2):
    kind = MSO_SHAPE.ROUNDED_RECTANGLE if radius else MSO_SHAPE.RECTANGLE
    shp = slide.shapes.add_shape(kind, px(x), px(y), px(w), px(h))
    if radius:
        shp.adjustments[0] = min(0.5, radius / min(w, h))
    if fill is None:
        shp.fill.background()
    else:
        shp.fill.solid()
        shp.fill.fore_color.rgb = fill
    if line is None:
        shp.line.fill.background()
    else:
        shp.line.color.rgb = line
        shp.line.width = px(line_px)
    style = shp._element.find(qn("p:style"))  # the theme's shadow and font colour: none
    if style is not None:
        shp._element.remove(style)
    shp.text_frame.text = ""
    return shp


def text(slide, x, y, w, h, paragraphs, *, font=BODY, size=24, color=INK, bold=False,
         italic=False, align=PP_ALIGN.LEFT, anchor=MSO_ANCHOR.TOP, spacing=None, frame=None):
    """A text box (or the text frame of `frame`) holding one paragraph per string."""
    if frame is None:
        tb = slide.shapes.add_textbox(px(x), px(y), px(w), px(h))
        tf = tb.text_frame
    else:
        tb, tf = frame, frame.text_frame
    tf.word_wrap = True
    tf.auto_size = MSO_AUTO_SIZE.NONE
    tf.margin_left = tf.margin_right = tf.margin_top = tf.margin_bottom = 0
    tf.vertical_anchor = anchor
    for i, line in enumerate(paragraphs):
        p = tf.paragraphs[0] if i == 0 else tf.add_paragraph()
        p.alignment = align
        if spacing:
            p.line_spacing = spacing
        r = p.add_run()
        r.text = line
        f = r.font
        f.name, f.size, f.bold, f.italic = font, fpt(size), bold, italic
        f.color.rgb = color
    return tb


def logo_png(svg: Path, work: Path) -> Path:
    pix = fitz.open(str(svg))[0].get_pixmap(matrix=fitz.Matrix(4, 4), alpha=True)
    out = work / "logo_dark.png"
    pix.save(str(out))
    return out


def cell_border(cell, color: RGBColor, width_px: float = 2) -> None:
    tcPr = cell._tc.get_or_add_tcPr()
    for tag in ("a:lnL", "a:lnR", "a:lnT", "a:lnB"):
        for old in tcPr.findall(qn(tag)):
            tcPr.remove(old)
        ln = etree.SubElement(tcPr, qn(tag), w=str(int(px(width_px))), cap="flat", cmpd="sng", algn="ctr")
        fill = etree.SubElement(ln, qn("a:solidFill"))
        etree.SubElement(fill, qn("a:srgbClr"), val=str(color))
        etree.SubElement(ln, qn("a:prstDash"), val="solid")
    # DrawingML wants the borders before the cell fill
    for fill in tcPr.findall(qn("a:solidFill")):
        tcPr.remove(fill)
        tcPr.append(fill)


def build_deck(base: Path):
    """The finished deck: (presentation, slide, scratch directory)."""
    inp = base / "input"
    assets = inp / "assets"
    with open(inp / "metrics.csv", newline="", encoding="utf-8") as fh:
        kpis = list(csv.DictReader(fh))
    with open(inp / "chart_data.csv", newline="", encoding="utf-8") as fh:
        chart_rows = list(csv.DictReader(fh))
    footnotes = ["rolling 90 days", "per store / week", "pilot estimate"]  # the source's footnotes

    prs = Presentation()
    prs.slide_width, prs.slide_height = px(W_PX), px(H_PX)
    s = prs.slides.add_slide(prs.slide_layouts[6])
    work = Path(tempfile.mkdtemp(prefix="onepager-build-"))

    # page background: a shape, not a picture
    rect(s, 0, 0, W_PX, H_PX, fill=PAGE)

    # header: logo, pill
    s.shapes.add_picture(str(logo_png(assets / "logo_dark.svg", work)), px(78), px(52), px(560), px(140))
    pill = rect(s, 1160, 70, 280, 72, fill=MIST, line=TEAL_LINE, radius=36)
    text(s, 0, 0, 0, 0, ["Operations", "playbook"], size=26, color=TEAL_DARK, bold=True,
         align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, spacing=0.95, frame=pill)

    # headline and subheadline
    text(s, 90, 212, 1100, 180, ["Operational clarity", "for every retail team."], font=HEAD, size=68,
         spacing=0.98)
    text(s, 94, 404, 1040, 110, [
        "NorthstarOS connects labor, inventory, and store execution into one operating layer "
        "for multi-site retail teams."], size=31, color=SLATE, spacing=1.05)

    # hero
    rect(s, 92, 539, 1346, 488, fill=WHITE, line=TEAL_LINE, radius=26)
    product = s.shapes.add_picture(str(assets / "hero_product_render.png"), px(108), px(555), height=px(456))
    product.left = px(765) - product.width // 2

    # KPI cards
    xs = (92, 527, 961)
    for k, (x, row) in enumerate(zip(xs, kpis)):
        rect(s, x, 1066, 376, 184, fill=WHITE, line=BORDER, radius=24)
        text(s, x + 28, 1088, 330, 62, [row["label"]], size=25, color=SLATE, spacing=0.95)
        text(s, x + 28, 1150, 330, 58, [row["value"]], font=HEAD, size=50, bold=True)
        text(s, x + 28, 1210, 330, 28, [footnotes[k]], size=22, color=TEAL_DARK)

    # feature cards
    features = [
        ("Workforce orchestration", "Standardize staff handoffs and daily store execution against plan.", "icon_security.png"),
        ("Demand-aware automation", "Send urgent work to the right owner before SLAs slip.", "icon_analytics.png"),
        ("Audit-ready execution", "Push repeatable operating motions into every location in minutes.", "icon_workflow.png"),
    ]
    for x, (title, body, icon) in zip(xs, features):
        rect(s, x, 1300, 376, 232, fill=WHITE, line=BORDER, radius=24)
        rect(s, x + 26, 1328, 80, 80, fill=MIST, line=TEAL_LINE, radius=16)
        s.shapes.add_picture(str(assets / "icon_set" / icon), px(x + 38), px(1340), px(56), px(56))
        text(s, x + 122, 1328, 240, 84, title.split(" ", 1), size=29, bold=True, spacing=0.95,
             anchor=MSO_ANCHOR.MIDDLE)
        text(s, x + 26, 1420, 330, 100, [body], size=24, color=SLATE, spacing=1.0)

    # growth snapshot
    text(s, 92, 1588, 700, 44, ["Growth snapshot"], size=34, bold=True)
    text(s, 92, 1634, 700, 32, ["Recent performance overview"], size=24, color=SLATE)

    rect(s, 92, 1676, 836, 459, fill=WHITE, line=BORDER, radius=26)
    text(s, 133, 1712, 700, 40, ["Workflow completion trend"], size=31, bold=True)
    text(s, 133, 1756, 700, 30, ["Rolling 6-month average"], size=23, color=SLATE)
    cd = CategoryChartData()
    cd.categories = [r["month"] for r in chart_rows]
    cd.add_series("Throughput index", [float(r["throughput_index"]) for r in chart_rows])
    gf = s.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS, px(118), px(1800), px(790), px(318), cd)
    ch = gf.chart
    ch.has_legend = False
    ch.has_title = False
    ch.font.name, ch.font.size = BODY, fpt(22)
    ch.font.color.rgb = SLATE
    ser = ch.plots[0].series[0]
    ser.smooth = False
    ser.format.line.color.rgb = TEAL
    ser.format.line.width = px(6)
    ser.marker.style = XL_MARKER_STYLE.CIRCLE
    ser.marker.size = 9
    ser.marker.format.fill.solid()
    ser.marker.format.fill.fore_color.rgb = TEAL
    ser.marker.format.line.color.rgb = WHITE
    va = ch.value_axis
    va.minimum_scale, va.maximum_scale, va.major_unit = 40, 100, 20
    va.has_major_gridlines = True
    va.major_gridlines.format.line.color.rgb = BORDER
    va.major_gridlines.format.line.width = px(2)
    va.format.line.fill.background()
    va.major_tick_mark = XL_TICK_MARK.NONE
    ca = ch.category_axis
    ca.format.line.color.rgb = BORDER
    ca.format.line.width = px(2)
    ca.major_tick_mark = XL_TICK_MARK.NONE
    ca.tick_label_position = XL_TICK_LABEL_POSITION.LOW

    # testimonial
    rect(s, 969, 1676, 469, 459, fill=WHITE, line=BORDER, radius=26)
    s.shapes.add_picture(str(assets / "replacement_headshot.png"), px(1006), px(1716), px(128), px(128))
    text(s, 1150, 1708, 268, 205, ["“We cut cross-store coordination time in half within six weeks.”"],
         font=HEAD, size=30, italic=True, spacing=1.02)
    text(s, 1008, 1924, 400, 96, ["Maya Chen", "VP of Store Operations", "Alder & Ash"], size=24,
         color=SLATE, spacing=1.0)
    tag = rect(s, 1008, 2035, 375, 48, fill=MIST, radius=24)
    text(s, 0, 0, 0, 0, ["pilot customer"], size=22, color=TEAL_DARK, align=PP_ALIGN.CENTER,
         anchor=MSO_ANCHOR.MIDDLE, frame=tag)

    # pricing table
    text(s, 92, 2172, 400, 40, ["Plans"], size=31, bold=True)
    rows = [("Plan", "Price", "Includes"),
            ("Starter", "$99 / store / month", "Task routing and checklists"),
            ("Growth", "$249 / store / month", "Routing + workload balancing"),
            ("Enterprise", "Custom", "Advanced analytics and playbooks")]
    tf = s.shapes.add_table(4, 3, px(92), px(2226), px(1346), px(244))
    tbl = tf.table
    tbl.first_row = True
    tbl.horz_banding = False
    for j, wcol in enumerate((284, 319, 743)):
        tbl.columns[j].width = px(wcol)
    for i in range(4):
        tbl.rows[i].height = px(61)
        for j in range(3):
            c = tbl.cell(i, j)
            c.fill.solid()
            c.fill.fore_color.rgb = RGBColor(0xF0, 0xFA, 0xF8) if i == 0 else WHITE
            c.margin_left, c.margin_right = px(14), px(10)
            c.margin_top = c.margin_bottom = px(4)
            c.vertical_anchor = MSO_ANCHOR.MIDDLE
            c.text = rows[i][j]
            r = c.text_frame.paragraphs[0].runs[0]
            r.font.name, r.font.size = BODY, fpt(25)
            r.font.bold = i == 0 or j == 0
            r.font.color.rgb = INK if (i == 0 or j == 0) else SLATE
            cell_border(c, BORDER)

    # footer band, CTA, QR
    rect(s, 90, 2477, 1350, 162, fill=INK, radius=40)
    text(s, 150, 2496, 720, 90, ["Bring every store workflow into one decision layer."], size=32,
         color=WHITE, bold=True, spacing=1.0)
    cta = rect(s, 896, 2505, 350, 60, fill=TEAL, radius=30)
    text(s, 0, 0, 0, 0, ["Book the 20-min walkthrough"], size=22, color=INK, bold=True,
         align=PP_ALIGN.CENTER, anchor=MSO_ANCHOR.MIDDLE, frame=cta)
    cta.text_frame.margin_left = cta.text_frame.margin_right = px(8)
    s.shapes.add_picture(str(assets / "qr_code.png"), px(1287), px(2487), px(111), px(111))
    text(s, 1287, 2600, 111, 26, ["Scan"], size=18, color=RGBColor(0xCB, 0xD5, 0xE1), align=PP_ALIGN.CENTER)

    return prs, s, work


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("base", type=Path)
    ap.add_argument("out", type=Path)
    a = ap.parse_args()
    prs, _, work = build_deck(a.base)
    a.out.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(a.out))
    shutil.rmtree(work)
