"""Reading and deterministic scoring of the submitted deck.

Ported from v1.1's scripts/score_onepager_output.py (inspect_pptx, the occlusion rules, the
text normalisation) and scripts/score_onepager_v2.py (placement anchors, chart check), with this
rebuild's changes:

- A paragraph's text joins its runs and fields in order and reads a line break (<a:br>, which
  Shift+Enter and python-pptx's "\\v" write) or a vertical tab as a space; v1.1 joined the runs
  with nothing, so "clarity<a:br/>for" became "clarityfor". A table cell joins its paragraphs
  with a space. A native chart's own title (c:title) is part of the text.
- Normalisation also maps Unicode dashes to "-", ignores spaces around "/" ("$99/store/month" is
  "$99 / store / month") and collapses the spaces left where other characters are removed.
- The chart check reads every visible chart and series: one series must hold exactly the six
  months and values of chart_data.csv, with no contradiction in comparable editing data.
  The series name is not checked (v1.1 accepted only a
  hidden list of names; the chart has no legend, so the name is never seen).
- KPI values and footnotes belong to a single card, and prices and inclusions to one plan in
  a native table. Small readable tables contribute text without satisfying the structure gate.
- The text item is the hit rate of v1.1's ten phrases (the eight requested edits, the section
  label and the chart title) times the hit rate of the thirteen pieces of copy the edit request
  leaves unchanged, so the requested edits keep their v1.1 weight and rewritten copy scales the
  whole item down.
- Text that cannot be seen does not count: shapes marked hidden (and everything in a hidden group)
  are skipped, and runs shorter than MIN_TEXT_PX = 12 px in the verifier's 1530-px-wide render are
  dropped from the text the checks read (their size from the run, the paragraph's defaults or the
  text body's list styles, times any autofit font scale; a run of unknown size counts). 12 px is
  6 pt on a 10-inch-wide page and about 3.2 pt on this Task's 5.4-inch page, where the reference's
  footnotes, CTA and tag are 5.8 pt (22 px) and legible, so a fixed 6 pt would drop real copy;
  a 1-pt run is 3.8 px.
- The structure gate keeps v1.1's single slide, a visible native chart and native table, no
  single full-slide raster, the occlusion rule (text, chart, table and pictures count only when
  at least half of each is not covered by a picture or filled shape above it), no picture larger
  than half the slide and all pictures together covering at most 85% of it (so the design cannot
  be a page-sized raster cut into tiles under live text), all of which the instruction now
  states. Every raster counts as a picture: `p:pic` elements, shapes with a picture fill
  (`a:blipFill` in their `spPr`), native tables and charts with any picture fill inside (counted
  with their frame), pictures and picture-filled shapes on the slide layout and master when the
  slide shows them, and a picture background on the slide, its layout or master (`p:bg` with an
  `a:blipFill`, or a theme background fill that is one), which covers the whole slide. A
  picture-filled shape also counts as a picture for placement. v1.1's hidden minimums (14 text
  boxes, 4 pictures) are gone. A deck with a relationship to an external file (a linked picture,
  OLE object, media, template; hyperlinks are allowed) is refused before LibreOffice opens it.

Anything that cannot be read as such a deck raises Unreadable, which the verifier scores 0.
"""

from __future__ import annotations

import posixpath
import re
import zipfile
from dataclasses import dataclass, field
from io import BytesIO
from xml.etree import ElementTree as ET

NS = {
    "a": "http://schemas.openxmlformats.org/drawingml/2006/main",
    "c": "http://schemas.openxmlformats.org/drawingml/2006/chart",
    "p": "http://schemas.openxmlformats.org/presentationml/2006/main",
    "r": "http://schemas.openxmlformats.org/officeDocument/2006/relationships",
    "rel": "http://schemas.openxmlformats.org/package/2006/relationships",
}
HYPERLINK = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/hyperlink"
MAX_PART_BYTES = 64 * 1024 * 1024

# v1.1's structural_constraints.json with its v2 overlay, as far as kept
MIN_TEXT_BOX_AREA = 0.0003
MIN_IMAGE_BOX_AREA = 0.0005
MIN_TABLE_BOX_AREA = 0.02
MIN_CHART_BOX_AREA = 0.01
MIN_UNOBSCURED = 0.5
MAX_PICTURE_RATIO = 0.5
MAX_TOTAL_PICTURE_RATIO = 0.85
MIN_TEXT_PX = 12.0
RENDER_WIDTH_PX = 1530

# v1.1's deterministic placement anchors (score_onepager_v2.PLACEMENT_ANCHORS)
PLACEMENT_ANCHORS = (("hero_render", "pic"), ("chart_panel", "chart"), ("pricing_table", "table"))
PLACEMENT_MIN_OVERLAP = 0.30


class Unreadable(Exception):
    """The file is not a readable single-slide PPTX of the kind the Task asks for."""


Box = tuple[int, int, int, int]


@dataclass
class TextBox:
    box: Box | None
    paragraphs: list[str]


@dataclass
class Table:
    box: Box | None
    rows: list[list[str]]
    substantial: bool = True


@dataclass
class Series:
    name: str
    categories: list[str]
    values: list[str]
    editing_data: str = "no linked workbook"


@dataclass
class Chart:
    box: Box | None
    title: str
    series: list[Series]


@dataclass
class Deck:
    slides: int
    width: int
    height: int
    texts: list[TextBox] = field(default_factory=list)
    tables: list[Table] = field(default_factory=list)
    charts: list[Chart] = field(default_factory=list)
    pictures: int = 0
    max_picture_ratio: float = 0.0
    total_picture_ratio: float = 0.0
    placement_objects: list[tuple[str, Box]] = field(default_factory=list)
    external: list[str] = field(default_factory=list)

    def pool(self) -> list[str]:
        """All visible text in slide order, then table cells, then chart titles."""
        out = [p for t in self.texts for p in t.paragraphs]
        out += [cell for table in self.tables for row in table.rows for cell in row if cell]
        out += [c.title for c in self.charts if c.title]
        return out


# ----------------------------------------------------------------------------- text helpers

def _local(tag: str) -> str:
    return tag.rsplit("}", 1)[-1]


def _sz(node: ET.Element | None) -> float | None:
    """A run property's size in points (sz is in hundredths of a point)."""
    if node is None:
        return None
    try:
        return int(node.attrib["sz"]) / 100.0
    except (KeyError, ValueError):
        return None


def _body_style(body: ET.Element | None) -> tuple[dict[int, float], float]:
    """(list-style default size per paragraph level, autofit font scale) of a text body."""
    levels, scale = {}, 1.0
    if body is None:
        return levels, scale
    lst = body.find("a:lstStyle", NS)
    if lst is not None:
        for lvl in range(1, 10):
            size = _sz(lst.find(f"a:lvl{lvl}pPr/a:defRPr", NS))
            if size is not None:
                levels[lvl - 1] = size
    fit = body.find("a:bodyPr/a:normAutofit", NS)
    if fit is not None:
        try:
            scale = int(fit.attrib.get("fontScale", "100000")) / 100000.0
        except ValueError:
            pass
    return levels, scale


def paragraph_text(p: ET.Element, levels: dict[int, float] | None = None, scale: float = 1.0,
                   min_pt: float = 0.0) -> str:
    """The paragraph's text: runs and fields in order, a line break as a space, runs smaller than
    min_pt points left out (a run of unknown size counts)."""
    ppr = p.find("a:pPr", NS)
    try:
        level = int(ppr.attrib.get("lvl", "0")) if ppr is not None else 0
    except ValueError:
        level = 0
    default = _sz(ppr.find("a:defRPr", NS)) if ppr is not None else None
    if default is None and levels:
        default = levels.get(level)
    parts = []
    for child in list(p):
        tag = _local(child.tag)
        if tag == "br":
            parts.append(" ")
        elif tag in ("r", "fld"):
            size = _sz(child.find("a:rPr", NS))
            size = default if size is None else size
            if size is not None and size * scale < min_pt:
                continue
            parts.extend(el.text or "" for el in child.iter(f"{{{NS['a']}}}t"))
    return "".join(parts).replace("\v", " ").strip()


def paragraphs(node: ET.Element, min_pt: float = 0.0) -> list[str]:
    """Paragraph texts of a text body (txBody, a table cell's, a chart title's rich text)."""
    body = node if node.find("a:bodyPr", NS) is not None or node.find("a:lstStyle", NS) is not None else node.find("a:txBody", NS)
    levels, scale = _body_style(body)
    return [t for t in (paragraph_text(p, levels, scale, min_pt) for p in node.iter(f"{{{NS['a']}}}p")) if t]


def normalize(text: str) -> str:
    s = text.lower().replace("\v", " ")
    s = re.sub("[‐-―−]", "-", s)
    s = re.sub(r"\s+", " ", s)
    s = re.sub(r"-\s+", "-", s)
    s = re.sub(r"\s*/\s*", "/", s)
    s = re.sub(r"[^a-z0-9%$./&+\- ]+", "", s)
    return re.sub(r"\s+", " ", s).strip()


# ----------------------------------------------------------------------------- geometry

def _transform(node: ET.Element, path: str) -> Box | None:
    xfrm = node.find(path, NS)
    if xfrm is None:
        return None
    off, ext = xfrm.find("a:off", NS), xfrm.find("a:ext", NS)
    if off is None or ext is None:
        return None
    try:
        return int(off.attrib["x"]), int(off.attrib["y"]), int(ext.attrib["cx"]), int(ext.attrib["cy"])
    except (KeyError, ValueError):
        return None


def _group_transform(node: ET.Element):
    xfrm = node.find("p:grpSpPr/a:xfrm", NS)
    if xfrm is None:
        return None
    try:
        off, ext = xfrm.find("a:off", NS), xfrm.find("a:ext", NS)
        coff, cext = xfrm.find("a:chOff", NS), xfrm.find("a:chExt", NS)
        return tuple(int(v) for v in (off.attrib["x"], off.attrib["y"], ext.attrib["cx"], ext.attrib["cy"],
                                      coff.attrib["x"], coff.attrib["y"], cext.attrib["cx"], cext.attrib["cy"]))
    except (AttributeError, KeyError, ValueError):
        return None


def _compose(box: Box | None, groups: list) -> Box | None:
    for g in reversed(groups):
        if box is None:
            return None
        ox, oy, ex, ey, cox, coy, cex, cey = g
        if cex == 0 or cey == 0:
            return None
        sx, sy = ex / cex, ey / cey
        x, y, w, h = box
        box = (round(ox + (x - cox) * sx), round(oy + (y - coy) * sy), round(w * sx), round(h * sy))
    return box


def _hidden(el: ET.Element) -> bool:
    for nv in list(el):
        if _local(nv.tag).startswith("nv"):
            c = nv.find("p:cNvPr", NS)
            return c is not None and c.attrib.get("hidden", "0") in ("1", "true")
    return False


def _placeholder(el: ET.Element) -> bool:
    return any(_local(nv.tag).startswith("nv") and nv.find("p:nvPr/p:ph", NS) is not None for nv in list(el))


def _objects(node: ET.Element, groups: list):
    """(kind, element, slide box) of every shown object, bottom to top; hidden shapes and the
    contents of hidden groups do not render and are skipped."""
    for child in list(node):
        tag = _local(child.tag)
        if tag in ("grpSp", "sp", "pic", "cxnSp", "graphicFrame") and _hidden(child):
            continue
        if tag == "grpSp":
            g = _group_transform(child)
            yield from _objects(child, groups + ([g] if g is not None else []))
        elif tag in ("sp", "pic", "cxnSp"):
            yield tag, child, _compose(_transform(child, "p:spPr/a:xfrm"), groups)
        elif tag == "graphicFrame":
            yield tag, child, _compose(_transform(child, "p:xfrm"), groups)
        elif tag == "AlternateContent":
            choice = child.find("{http://schemas.openxmlformats.org/markup-compatibility/2006}Fallback")
            if choice is not None:
                yield from _objects(choice, groups)


def _clip(box: Box | None, sw: int, sh: int):
    if box is None:
        return None
    x, y, w, h = box
    left, top, right, bottom = max(0, x), max(0, y), min(sw, x + w), min(sh, y + h)
    if right <= left or bottom <= top:
        return None
    return left, top, right, bottom


def _union_area(rects) -> int:
    if not rects:
        return 0
    xs = sorted({r[0] for r in rects} | {r[2] for r in rects})
    area = 0
    for left, right in zip(xs, xs[1:]):
        spans = sorted((r[1], r[3]) for r in rects if r[0] < right and r[2] > left)
        if not spans:
            continue
        covered, (top, bottom) = 0, spans[0]
        for t, b in spans[1:]:
            if t > bottom:
                covered += bottom - top
                top, bottom = t, b
            else:
                bottom = max(bottom, b)
        covered += bottom - top
        area += (right - left) * covered
    return area


def _visible(box: Box | None, covers, sw: int, sh: int, min_area: float) -> bool:
    """v1.1's _counts_as_uncovered_visible: a box without a transform counts; otherwise at least
    min_area of the slide and MIN_UNOBSCURED of itself must be left uncovered by later covers."""
    if box is None:
        return True
    clipped = _clip(box, sw, sh)
    if clipped is None:
        return False
    target = (clipped[2] - clipped[0]) * (clipped[3] - clipped[1])
    if target == 0:
        return False
    overlaps = []
    for c in covers:
        cc = _clip(c, sw, sh)
        if cc is None:
            continue
        r = (max(clipped[0], cc[0]), max(clipped[1], cc[1]), min(clipped[2], cc[2]), min(clipped[3], cc[3]))
        if r[2] > r[0] and r[3] > r[1]:
            overlaps.append(r)
    uncovered = max(0, target - min(target, _union_area(overlaps)))
    return uncovered / (sw * sh) >= min_area and uncovered / target >= MIN_UNOBSCURED


def _opaque(kind: str, el: ET.Element) -> bool:
    if kind == "pic":
        return True
    if kind != "sp":
        return False
    sp_pr = el.find("p:spPr", NS)
    if sp_pr is None or sp_pr.find("a:noFill", NS) is not None:
        return False
    return any(sp_pr.find(p, NS) is not None for p in ("a:solidFill", "a:gradFill", "a:blipFill", "a:pattFill"))


def _blip_filled(el: ET.Element) -> bool:
    sp_pr = el.find("p:spPr", NS)
    return sp_pr is not None and sp_pr.find("a:blipFill", NS) is not None


# ----------------------------------------------------------------------------- reading

class _Package:
    def __init__(self, data: bytes):
        try:
            self.zip = zipfile.ZipFile(BytesIO(data))
            self.names = set(self.zip.namelist())
        except (zipfile.BadZipFile, ValueError, OSError) as exc:
            raise Unreadable(f"not a ZIP package: {exc}") from exc

    def xml(self, name: str) -> ET.Element:
        if name not in self.names:
            raise Unreadable(f"part {name} is missing")
        try:
            info = self.zip.getinfo(name)
            if info.file_size > MAX_PART_BYTES:
                raise Unreadable(f"part {name} is larger than {MAX_PART_BYTES} bytes")
            return ET.fromstring(self.zip.read(name))
        except Unreadable:
            raise
        except Exception as exc:  # zlib, CRC, XML errors
            raise Unreadable(f"part {name} cannot be read: {exc}") from exc

    def rels(self, part: str) -> dict[str, tuple[str, str, str]]:
        """{Id: (Type, resolved target, TargetMode)} of a part's relationships."""
        folder, base = posixpath.split(part)
        rels_name = posixpath.join(folder, "_rels", base + ".rels")
        if rels_name not in self.names:
            return {}
        out = {}
        for rel in self.xml(rels_name).findall("rel:Relationship", NS):
            target = rel.attrib.get("Target", "")
            mode = rel.attrib.get("TargetMode", "Internal")
            if mode != "External":
                target = target.lstrip("/") if target.startswith("/") else posixpath.normpath(posixpath.join(folder, target))
            out[rel.attrib.get("Id", "")] = (rel.attrib.get("Type", ""), target, mode)
        return out

    def external(self) -> list[str]:
        found = []
        for name in sorted(self.names):
            if not name.endswith(".rels"):
                continue
            for rel in self.xml(name).findall("rel:Relationship", NS):
                if rel.attrib.get("TargetMode") == "External" and rel.attrib.get("Type") != HYPERLINK:
                    found.append(f"{name}: {rel.attrib.get('Type', '').rsplit('/', 1)[-1]} -> {rel.attrib.get('Target', '')}")
        return found


def _workbook_range(book: _Package, formula: str) -> list[str | None] | None:
    """Read direct ranges only. Blank cells are empty strings; unevaluated formulas are unknown."""
    from openpyxl.utils.cell import get_column_letter, range_boundaries

    sheet_name, _, address = formula.rpartition("!")
    if not sheet_name or not re.fullmatch(r"\$?[A-Za-z]{1,3}\$?\d+:\$?[A-Za-z]{1,3}\$?\d+", address):
        return None
    left, top, right, bottom = range_boundaries(address)
    if (left != right and top != bottom) or not 0 < (right - left + 1) * (bottom - top + 1) <= 100:
        return None
    workbook = "xl/workbook.xml"
    sheets = book.xml(workbook).findall("{*}sheets/{*}sheet")
    sheet_name = sheet_name.removeprefix("=").strip("'").replace("''", "'")
    if "[" in sheet_name or ":" in sheet_name:
        return None
    sheet = next((sheet for sheet in sheets if sheet.get("name", "").lower() == sheet_name.lower()), None)
    if sheet is None:
        return []
    target = book.rels(workbook)[sheet.attrib[f"{{{NS['r']}}}id"]][1]
    cells = {cell.get("r"): cell for cell in book.xml(target).findall("{*}sheetData/{*}row/{*}c")}
    strings = _rel_target(book, workbook, "sharedStrings")
    shared = book.xml(strings).findall("{*}si") if strings else []
    values = []
    for row in range(top, bottom + 1):
        for column in range(left, right + 1):
            cell = cells.get(f"{get_column_letter(column)}{row}")
            if cell is None:
                values.append("")
                continue
            value = cell.findtext("{*}v")
            if not value and cell.find("{*}f") is not None:
                values.append(None)
                continue
            if cell.get("t") in ("s", "inlineStr"):
                source = shared[int(value)] if cell.get("t") == "s" and value else cell
                value = "".join(node.text or "" for node in source.findall(".//{*}t"))
            values.append((value or "").strip())
    return values


def _editing_data(book: _Package, node: ET.Element, series: Series) -> str:
    complete = True
    for key, cached in (("cat", series.categories), ("val", series.values)):
        formula = node.findtext(f"c:{key}//c:f", "", NS)
        mismatch = "value mismatch" if key == "val" else "category mismatch"
        try:
            cells = _workbook_range(book, formula)
            if cells is None:
                complete = False
                continue
            if len(cells) != len(cached):
                return mismatch
            for cell, point in zip(cells, cached):
                if cell is None or (key == "cat" and cell.isdigit()):
                    complete = False
                elif key == "val" and float(cell) != float(point):
                    return mismatch
                elif key == "cat" and cell != point:
                    return mismatch
        except (Unreadable, KeyError, IndexError, ValueError):
            return mismatch
    return "consistent" if complete else "not fully comparable"


def _chart(pkg: _Package, part: str, box: Box | None, min_pt: float = 0.0) -> Chart:
    root = pkg.xml(part)
    title_el = root.find("c:chart/c:title", NS)
    title = ""
    if title_el is not None:
        rich = title_el.find("c:tx/c:rich", NS)
        if rich is not None:
            title = " ".join(paragraphs(rich, min_pt))
        else:
            title = " ".join((v.text or "").strip() for v in title_el.findall("c:tx/c:strRef/c:strCache/c:pt/c:v", NS))

    def points(node: ET.Element | None) -> list[str]:
        if node is None:
            return []
        pts = []
        for pt in node.iter(f"{{{NS['c']}}}pt"):
            v = pt.find("c:v", NS)
            try:
                idx = int(pt.attrib.get("idx", len(pts)))
            except ValueError:
                idx = len(pts)
            pts.append((idx, (v.text or "").strip() if v is not None else ""))
        return [v for _, v in sorted(pts)]

    editing = root.find("c:externalData", NS)
    book = None
    workbook_status = "not comparable"
    if editing is not None:
        relation = pkg.rels(part).get(editing.get(f"{{{NS['r']}}}id"))
        if not relation or relation[1] not in pkg.names:
            workbook_status = "missing linked workbook"
        elif relation[2] == "Internal" and relation[1].lower().endswith(".xlsx"):
            try:
                if pkg.zip.getinfo(relation[1]).file_size <= MAX_PART_BYTES:
                    book = _Package(pkg.zip.read(relation[1]))
            except (Unreadable, zipfile.BadZipFile):
                workbook_status = "unreadable linked workbook"
    series = []
    for ser in root.iter(f"{{{NS['c']}}}ser"):
        name = " ".join((v.text or "") for v in ser.findall("c:tx//c:v", NS))
        item = Series(name, points(ser.find("c:cat", NS)), points(ser.find("c:val", NS)))
        if editing is not None:
            item.editing_data = _editing_data(book, ser, item) if book else workbook_status
        series.append(item)
    return Chart(box, title, series)


def _rel_target(pkg: _Package, part: str, kind: str) -> str | None:
    for typ, target, mode in pkg.rels(part).values():
        if typ.endswith("/" + kind) and mode != "External" and target in pkg.names:
            return target
    return None


def _bg_is_raster(pkg: _Package, root: ET.Element, master: str | None) -> bool | None:
    """Whether a part's own background is a picture; None when the part has no background."""
    bg = root.find("p:cSld/p:bg", NS)
    if bg is None:
        return None
    if bg.find("p:bgPr/a:blipFill", NS) is not None:
        return True
    ref = bg.find("p:bgRef", NS)
    if ref is not None and master:
        try:
            idx = int(ref.attrib.get("idx", "0"))
        except ValueError:
            idx = 0
        theme = _rel_target(pkg, master, "theme")
        if idx >= 1001 and theme:
            styles = pkg.xml(theme).find("a:themeElements/a:fmtScheme/a:bgFillStyleLst", NS)
            fills = list(styles) if styles is not None else []
            if idx - 1001 < len(fills) and _local(fills[idx - 1001].tag) == "blipFill":
                return True
    return False


def _shows_master_shapes(root: ET.Element) -> bool:
    return root.attrib.get("showMasterSp", "1") not in ("0", "false")


def reference_hero(data: bytes) -> bytes:
    """The largest picture in the private single-slide reference is the product asset."""
    package = _Package(data)
    slide = _rel_target(package, "ppt/presentation.xml", "slide")
    tree = package.xml(slide).find("p:cSld/p:spTree", NS)
    pictures = [(box[2] * box[3], node) for kind, node, box in _objects(tree, []) if kind == "pic" and box]
    picture = max(pictures, key=lambda item: item[0])[1]
    embedded = picture.find("p:blipFill/a:blip", NS).attrib[f"{{{NS['r']}}}embed"]
    return package.zip.read(package.rels(slide)[embedded][1])


def read_deck(data: bytes) -> Deck:
    pkg = _Package(data)
    pres_rels = pkg.rels("ppt/presentation.xml")
    pres = pkg.xml("ppt/presentation.xml")
    slide_ids = pres.findall("p:sldIdLst/p:sldId", NS)
    slide_parts = [pres_rels.get(s.attrib.get(f"{{{NS['r']}}}id", ""), ("", "", ""))[1] for s in slide_ids]
    size = pres.find("p:sldSz", NS)
    try:
        sw, sh = int(size.attrib["cx"]), int(size.attrib["cy"])
    except (AttributeError, KeyError, ValueError) as exc:
        raise Unreadable("presentation.xml has no slide size") from exc
    if sw <= 0 or sh <= 0:
        raise Unreadable(f"slide size {sw} x {sh} is not usable")
    deck = Deck(slides=len(slide_parts), width=sw, height=sh, external=pkg.external())
    if not slide_parts:
        return deck
    part = slide_parts[0]
    slide = pkg.xml(part)
    rels = pkg.rels(part)
    tree = slide.find("p:cSld/p:spTree", NS)
    if tree is None:
        return deck
    area = sw * sh
    full = (0, 0, sw, sh)
    # points per rendered pixel at RENDER_WIDTH_PX: 1 pt = 12700 EMU
    min_pt = MIN_TEXT_PX * sw / (RENDER_WIDTH_PX * 12700)

    # The layout and master under the slide: their non-placeholder shapes render below the
    # slide's when the slide (and, for the master, the layout) shows master shapes.
    layout = _rel_target(pkg, part, "slideLayout")
    layout_root = pkg.xml(layout) if layout else None
    master = _rel_target(pkg, layout, "slideMaster") if layout else None
    master_root = pkg.xml(master) if master else None
    under: list[tuple[str, ET.Element, Box | None]] = []
    if _shows_master_shapes(slide):
        for root, shown in ((master_root, layout_root is None or _shows_master_shapes(layout_root)), (layout_root, True)):
            t = root.find("p:cSld/p:spTree", NS) if root is not None and shown else None
            if t is not None:
                under += [o for o in _objects(t, []) if not _placeholder(o[1])]

    def raster(kind: str, el: ET.Element) -> bool:
        if kind == "pic":
            return True
        if kind == "sp":
            return _blip_filled(el)
        if kind == "graphicFrame":
            if el.find(".//a:blipFill", NS) is not None:
                return True
            ref = el.find(".//c:chart", NS)
            target = rels.get(ref.attrib.get(f"{{{NS['r']}}}id", "")) if ref is not None else None
            return bool(target and target[2] != "External" and target[1] in pkg.names
                        and pkg.xml(target[1]).find(".//a:blipFill", NS) is not None)
        return False

    # The effective background: the slide's, else its layout's, else its master's.
    background = None
    for root in (slide, layout_root, master_root):
        if root is not None:
            background = _bg_is_raster(pkg, root, master)
            if background is not None:
                break

    objects = list(_objects(tree, []))
    stack = under + objects  # bottom to top
    opaque = [(i, b) for i, (k, e, b) in enumerate(stack) if _opaque(k, e) and _clip(b, sw, sh) is not None]
    rasters = [(i, b) for i, (k, e, b) in enumerate(stack) if raster(k, e)]
    if background:
        rasters.insert(0, (-1, full))
    # v1.1: the union of every picture, visible or not
    deck.total_picture_ratio = _union_area([c for _, b in rasters for c in [_clip(b, sw, sh)] if c is not None]) / area
    for i, box in rasters:
        covers = [b for j, b in opaque if j > i]
        if _visible(box, covers, sw, sh, MIN_IMAGE_BOX_AREA):
            deck.pictures += 1
            clipped = _clip(box, sw, sh)
            if clipped is not None:
                ratio = (clipped[2] - clipped[0]) * (clipped[3] - clipped[1]) / area
                deck.max_picture_ratio = max(deck.max_picture_ratio, ratio)

    offset = len(under)
    for index, (kind, el, box) in enumerate(objects):
        covers = [b for j, b in opaque if j > index + offset]
        if box is not None:
            if kind == "graphicFrame":
                gd = el.find(".//a:graphicData", NS)
                uri = gd.attrib.get("uri", "") if gd is not None else ""
                deck.placement_objects.append(("chart" if uri.endswith("/chart") else "table" if uri.endswith("/table") else "graphicFrame", box))
            elif kind == "sp" and _blip_filled(el):
                deck.placement_objects.append(("pic", box))
            else:
                deck.placement_objects.append((kind, box))
        if kind == "sp":
            body = el.find("p:txBody", NS)
            texts = paragraphs(body, min_pt) if body is not None else []
            if texts and _visible(box, covers, sw, sh, MIN_TEXT_BOX_AREA):
                deck.texts.append(TextBox(box, texts))
        elif kind == "graphicFrame":
            gd = el.find(".//a:graphicData", NS)
            uri = gd.attrib.get("uri", "") if gd is not None else ""
            if uri.endswith("/table"):
                if _visible(box, covers, sw, sh, MIN_TEXT_BOX_AREA):
                    rows = [[" ".join(paragraphs(tc, min_pt)) for tc in tr.findall("a:tc", NS)]
                            for tr in el.iter(f"{{{NS['a']}}}tr")]
                    deck.tables.append(Table(box, rows, _visible(box, covers, sw, sh, MIN_TABLE_BOX_AREA)))
            elif uri.endswith("/chart"):
                ref = el.find(".//c:chart", NS)
                rid = ref.attrib.get(f"{{{NS['r']}}}id", "") if ref is not None else ""
                target = rels.get(rid)
                if target and target[2] != "External" and _visible(box, covers, sw, sh, MIN_CHART_BOX_AREA):
                    deck.charts.append(_chart(pkg, target[1], box, min_pt))
    return deck


# ----------------------------------------------------------------------------- gate and scores

def structure_problem(deck: Deck) -> str | None:
    """Why the deck fails the stated structure (a whole-Task 0), or None."""
    if deck.slides != 1:
        return f"the deck has {deck.slides} slides; the one-pager is a single slide"
    if deck.external:
        return "the deck links external files: " + "; ".join(deck.external[:5])
    if deck.pictures == 1 and deck.max_picture_ratio > 0.92 and not (deck.texts or deck.tables or deck.charts):
        return "the slide is a single full-slide picture"
    if not deck.charts:
        return "no visible native chart"
    if not any(table.substantial for table in deck.tables):
        return "no visible page-scale native table"
    if deck.max_picture_ratio > MAX_PICTURE_RATIO:
        return f"a picture covers {deck.max_picture_ratio:.0%} of the slide (at most half is allowed)"
    if deck.total_picture_ratio > MAX_TOTAL_PICTURE_RATIO:
        return f"pictures cover {deck.total_picture_ratio:.0%} of the slide together (at most 85% is allowed)"
    return None


def _contains(haystack: str, needle: str) -> bool:
    return normalize(needle) in haystack


def text_score(deck: Deck, expected: dict) -> tuple[float, dict]:
    """(hit rate of v1.1's ten phrases) x (hit rate of the thirteen unchanged phrases)."""
    haystack = normalize(" ".join(deck.pool()))
    v11 = {k: _contains(haystack, v) for k, v in {**expected["requested_text"], **expected["v11_kept_text"]}.items()}
    records = business_records(deck, expected)
    kept = {key: any(_field(record, phrase) for record in records[key]) if key in records
            else _contains(haystack, phrase) for key, phrase in expected["preserved_text"].items()}
    score = (sum(v11.values()) / len(v11)) * (sum(kept.values()) / len(kept))
    return score, {**v11, **kept}


def _center_y(box: Box) -> float:
    return box[1] + box[3] / 2


def _union(boxes: list[Box]) -> Box:
    x0 = min(b[0] for b in boxes)
    y0 = min(b[1] for b in boxes)
    x1 = max(b[0] + b[2] for b in boxes)
    y1 = max(b[1] + b[3] for b in boxes)
    return x0, y0, x1 - x0, y1 - y0


def _label_holders(texts: list[TextBox], lab: str) -> list[list[TextBox]]:
    """Text boxes holding the label: single boxes when any holds it whole, otherwise the
    shortest runs of up to three consecutive boxes (a label split over boxes) that hold it."""
    singles = [[t] for t in texts if lab in normalize(" ".join(t.paragraphs))]
    if singles:
        return singles
    joined = lambda run: normalize(" ".join(" ".join(t.paragraphs) for t in run))  # noqa: E731
    runs = []
    for size in (2, 3):
        for i in range(len(texts) - size + 1):
            run = texts[i:i + size]
            if lab in joined(run) and lab not in joined(run[1:]) and lab not in joined(run[:-1]):
                runs.append(run)
        if runs:
            return runs
    return []


def _field(record: str, value: str) -> bool:
    return re.search(r"(?<![\w.$%/+\-])" + re.escape(normalize(value)) + r"(?![\w%$/]|\.\d)", record) is not None


def _table_records(table: Table, labels: dict[str, str], pricing: bool):
    rows = [[normalize(cell) for cell in row] for row in table.rows]
    columns = [[row[index] for row in rows if index < len(row)]
               for index in range(max(map(len, rows), default=0))]

    def holds(cell, label):
        if pricing:
            return cell == label or cell.startswith((label + " $", label + " custom"))
        return _field(cell, label)

    for line in rows + columns:
        owners = [key for key, label in labels.items() if any(holds(cell, label) for cell in line)]
        if len(owners) == 1:
            yield owners[0], normalize(" ".join(line))


def business_records(deck: Deck, expected: dict) -> dict[str, list[str]]:
    """Collect single-owner rows/columns and nearby, horizontally aligned card text."""
    cards = {f"kpi_footnote_{index}": normalize(item["label"]) for index, item in enumerate(expected["kpis"], 1)}
    plans = {f"includes_{index}": normalize(item["plan"]) for index, item in enumerate(expected["pricing"], 1)}
    records = {key: [] for key in cards | plans}
    for table in deck.tables:
        for key, record in _table_records(table, cards, False):
            records[key].append(record)
        if table.substantial:
            for key, record in _table_records(table, plans, True):
                records[key].append(record)

    anchors = []
    for key, label in cards.items():
        for group in _label_holders(deck.texts, label):
            own = normalize(" ".join(" ".join(item.paragraphs) for item in group))
            if not _field(own, label) or any(_field(own, other) for other in cards.values() if other != label):
                continue
            records[key].append(own)
            boxes = [item.box for item in group if item.box]
            if boxes:
                anchors.append((key, _union(boxes)))
    assigned = {key: [] for key in cards}
    for item in deck.texts:
        if item.box is None:
            continue
        content = normalize(" ".join(item.paragraphs))
        if any(_field(content, label) for label in cards.values()):
            continue
        left, _, width, _ = item.box
        candidates = []
        for key, anchor in anchors:
            overlap = min(left + width, anchor[0] + anchor[2]) - max(left, anchor[0])
            vertical = abs(_center_y(item.box) - _center_y(anchor))
            if overlap > 0 and vertical <= 0.10 * deck.height:
                horizontal = abs(left + width / 2 - anchor[0] - anchor[2] / 2)
                candidates.append((horizontal + vertical, key))
        if candidates:
            assigned[min(candidates)[1]].append((item.box[1], left, content))
    for key, items in assigned.items():
        if items:
            records[key].append(normalize(" ".join(content for _, _, content in sorted(items))))
    return records


def numeric_score(deck: Deck, expected: dict) -> tuple[float, dict[str, bool]]:
    records = business_records(deck, expected)
    detail = {}
    for index, kpi in enumerate(expected["kpis"], 1):
        card = records[f"kpi_footnote_{index}"]
        detail[f"kpi_{index}_label"] = bool(card)
        detail[f"kpi_{index}_value_in_card"] = any(_field(record, kpi["value"]) for record in card)
    for index, row in enumerate(expected["pricing"], 1):
        plan = records[f"includes_{index}"]
        detail[f"plan_{row['plan']}"] = bool(plan)
        detail[f"price_{row['plan']}_in_row"] = any(_field(record, row["price"]) for record in plan)
    return sum(detail.values()) / len(detail), detail


def chart_score(deck: Deck, expected: dict) -> tuple[float, dict]:
    want_cats = [c.strip() for c in expected["chart"]["categories"]]
    want_vals = [float(v) for v in expected["chart"]["values"]]
    seen = []
    for chart in deck.charts:
        for ser in chart.series:
            seen.append({"categories": ser.categories, "values": ser.values, "editing_data": ser.editing_data})
            if ser.editing_data.endswith("mismatch") or ser.editing_data in (
                    "missing linked workbook", "unreadable linked workbook"):
                continue
            try:
                vals = [float(v) for v in ser.values]
            except ValueError:
                continue
            if ser.categories == want_cats and vals == want_vals:
                return 1.0, {"matched": True, "editing_data": ser.editing_data}
    return 0.0, {"matched": False, "series_seen": seen[:6]}


def placement_score(deck: Deck, regions: dict[str, Box], ref_size: tuple[int, int]) -> tuple[float, dict[str, bool]]:
    sx, sy = ref_size[0] / deck.width, ref_size[1] / deck.height
    objs = [(k, (round(b[0] * sx), round(b[1] * sy), round(b[2] * sx), round(b[3] * sy))) for k, b in deck.placement_objects]

    def overlap(e: Box, r: Box) -> float:
        ix = max(0, min(e[0] + e[2], r[0] + r[2]) - max(e[0], r[0]))
        iy = max(0, min(e[1] + e[3], r[1] + r[3]) - max(e[1], r[1]))
        smaller = min(e[2] * e[3], r[2] * r[3])
        return ix * iy / smaller if ix * iy and smaller > 0 else 0.0

    detail = {f"{label}:{kind}": any(k == kind and overlap(b, regions[label]) >= PLACEMENT_MIN_OVERLAP for k, b in objs)
              for label, kind in PLACEMENT_ANCHORS}
    return sum(detail.values()) / len(detail), detail
