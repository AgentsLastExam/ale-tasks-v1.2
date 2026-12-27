"""Score the static TP53 view: visible text and track results, ruler registration,
and numerical BigWig summaries at the resolution of each eligible contour."""

from __future__ import annotations

import bisect
import heapq
import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Any

from visibility import Paint
from tracks import track_check

CHROM = "chr17"
START = 7571651          # 1-based, inclusive, as the instruction writes the locus
END = 7590910
WINDOW0 = (START - 1, END)   # the same window 0-based, half-open
MIN_BINS = 24
MAX_BINS = 96
SIGNAL_MIN_RHO = 0.75
MAX_CANDIDATES = 20

NUMBER = r"[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?"
IDENTITY = (1.0, 0.0, 0.0, 1.0, 0.0, 0.0)
GRAPHICAL_TAGS = {"rect", "path", "polygon", "polyline", "circle", "ellipse", "line"}
# Containers whose content is never drawn where it stands.
NOT_RENDERED = {
    "defs", "clipPath", "mask", "marker", "pattern", "symbol", "script", "style", "metadata",
    "title", "desc", "linearGradient", "radialGradient", "filter", "foreignObject",
}
INLINE_TEXT = {"tspan", "textPath", "a"}
STYLE_KEYS = {
    "fill", "stroke", "display", "visibility", "opacity", "fill-opacity", "stroke-opacity",
    "font-size", "text-anchor", "stroke-width",
}
SVG_NAMESPACE = "{http://www.w3.org/2000/svg}"


@dataclass
class SvgScoreResult:
    score: float
    checks: dict[str, bool]
    notes: list[str]
    signal: dict[str, Any] = field(default_factory=dict)


def _local(tag: Any) -> str:
    if not isinstance(tag, str):          # comments and processing instructions
        return ""
    return tag.rsplit("}", 1)[-1]


def _own_style(elem: ET.Element, sheet: "TextStyles | None" = None, chain: tuple | None = None) -> dict[str, str]:
    """Presentation attributes, then matching <style> rules (text only; by specificity, then
    order), then inline style declarations, the CSS cascade's order."""
    style = {key: value.strip() for key, value in elem.attrib.items() if key in STYLE_KEYS}
    if sheet is not None and sheet.rules and chain is not None:
        style.update(sheet.matching(chain))
    for declaration in elem.get("style", "").split(";"):
        key, separator, value = declaration.partition(":")
        if separator:
            style[key.strip().lower()] = value.replace("!important", "").strip()
    return style


# ---------------------------------------------------------------- <style> rules for text

CSS_MAX_BYTES = 1_000_000
CSS_MAX_RULES = 1_000
CSS_MAX_DEPTH = 200          # ancestors a descendant selector looks through
CSS_MAX_WORK = 5_000_000     # selector checks per SVG; past it the rest of the text is unstyled
_COMPOUND = re.compile(r"^(\*|[A-Za-z][\w-]*)?((?:[.#][\w-]+)*)$")


def _css_blocks(css: str) -> list[tuple[str, str]]:
    """(prelude, body) of each top-level rule, in one linear pass: comments removed (an unclosed
    one runs to the end), @-rules with their blocks and nested blocks skipped."""
    pieces, position = [], 0
    while True:
        start = css.find("/*", position)
        if start < 0:
            pieces.append(css[position:])
            break
        pieces.append(css[position:start])
        end = css.find("*/", start + 2)
        if end < 0:
            break
        position = end + 2
    css = "".join(pieces)
    blocks: list[tuple[str, str]] = []
    depth, prelude_start, body_start, at_rule, nested, first_seen = 0, 0, 0, False, False, False
    for index, char in enumerate(css):
        if depth == 0 and not first_seen and not char.isspace():
            first_seen, at_rule = True, char == "@"
        if char == "{":
            if depth == 0:
                body_start, nested = index + 1, False
            else:
                nested = True
            depth += 1
        elif char == "}":
            if depth == 0:
                prelude_start, first_seen, at_rule = index + 1, False, False
                continue
            depth -= 1
            if depth == 0:
                if not at_rule and not nested:
                    blocks.append((css[prelude_start:body_start - 1], css[body_start:index]))
                prelude_start, first_seen, at_rule = index + 1, False, False
        elif char == ";" and depth == 0 and at_rule:
            prelude_start, first_seen, at_rule = index + 1, False, False
    return blocks


def _descriptor(elem: ET.Element) -> tuple[str, frozenset, str | None]:
    return _local(elem.tag), frozenset((elem.get("class") or "").split()), elem.get("id")


class TextStyles:
    """The SVG's <style> rules as they apply to text: selectors made of a type or *, .class and
    #id parts, comma lists and descendant combinators; rules with any other selector syntax
    (>, +, ~, [attr], :pseudo) are ignored, and so are @-rules. Only the properties in
    STYLE_KEYS are read (text paint and layout, and the stroke width of tick marks). The signal is read without stylesheets: the instruction asks for it in
    presentation attributes or inline style. The stylesheet is read in one linear pass (at most
    CSS_MAX_BYTES), rules are indexed by their last compound's id, class or type, and selector
    checks are bounded (CSS_MAX_RULES, CSS_MAX_DEPTH, CSS_MAX_WORK): 320 KB of brace-less text
    or of unclosed comments reads in about 0.02 s."""

    def __init__(self, root: ET.Element):
        css = "".join("".join(elem.itertext()) for elem in root.iter() if _local(elem.tag) == "style")
        rules = []
        for selectors, body in _css_blocks(css[:CSS_MAX_BYTES]):
            declarations = {}
            for declaration in body.split(";"):
                key, separator, value = declaration.partition(":")
                key = key.strip().lower()
                if separator and key in STYLE_KEYS:
                    declarations[key] = value.replace("!important", "").strip()
            if not declarations:
                continue
            for selector in selectors.split(","):
                compounds = []
                for part in selector.split():
                    match = _COMPOUND.match(part)
                    if not match or not part:
                        compounds = []
                        break
                    tag = None if match.group(1) in (None, "*") else match.group(1)
                    pieces = re.findall(r"([.#])([\w-]+)", match.group(2))
                    classes = frozenset(name for kind, name in pieces if kind == ".")
                    ids = {name for kind, name in pieces if kind == "#"}
                    compounds.append((tag, classes, ids))
                if not compounds:
                    continue
                specificity = (sum(len(c[2]) for c in compounds), sum(len(c[1]) for c in compounds),
                               sum(c[0] is not None for c in compounds))
                rules.append((specificity, len(rules), compounds, declarations))
            if len(rules) >= CSS_MAX_RULES:
                break
        self.rules = sorted(rules, key=lambda rule: (rule[0], rule[1]))
        self.index: dict[tuple, list[int]] = {}
        for position, (_, _, compounds, _) in enumerate(self.rules):
            tag, classes, ids = compounds[-1]
            key = (("#", min(ids)) if ids else (".", min(classes)) if classes
                   else ("t", tag) if tag is not None else ("*",))
            self.index.setdefault(key, []).append(position)
        self.work = 0

    @staticmethod
    def _fits(compound, descriptor) -> bool:
        tag, classes, ids = compound
        elem_tag, elem_classes, elem_id = descriptor
        return ((tag is None or tag == elem_tag) and classes <= elem_classes
                and all(ident == elem_id for ident in ids))

    def matching(self, chain: tuple) -> dict[str, str]:
        """Declarations for the element at the head of chain, a (descriptor, parent chain) list."""
        found: dict[str, str] = {}
        elem_tag, elem_classes, elem_id = chain[0]
        keys = [("*",), ("t", elem_tag)] + [(".", name) for name in elem_classes]
        if elem_id is not None:
            keys.append(("#", elem_id))
        positions = sorted({p for key in keys for p in self.index.get(key, ())})
        for position in positions:
            if self.work > CSS_MAX_WORK:
                break
            _, _, compounds, declarations = self.rules[position]
            self.work += 1
            if not self._fits(compounds[-1], chain[0]):
                continue
            wanted, node, depth = len(compounds) - 2, chain[1], 0
            while wanted >= 0 and node is not None and depth < CSS_MAX_DEPTH:
                self.work += 1
                if self._fits(compounds[wanted], node[0]):
                    wanted -= 1
                node, depth = node[1], depth + 1
            if wanted < 0:
                found.update(declarations)
        return found


def _fraction(raw: str | None) -> float:
    """An opacity value; unparseable values are ignored (treated as 1), as a browser does."""
    if raw is None:
        return 1.0
    raw = raw.strip()
    try:
        value = float(raw[:-1]) / 100 if raw.endswith("%") else float(raw)
    except ValueError:
        return 1.0
    if not math.isfinite(value):
        return 1.0
    return min(1.0, max(0.0, value))


# ---------------------------------------------------------------- rendered text

# Keep the bounds estimate in sync with the default 12 px text in librsvg.
TEXT_ROOT_STATE = {
    "visibility": "visible", "opacity": 1.0, "fill": "black", "stroke": "none",
    "fill-opacity": "1", "stroke-opacity": "1", "font-size": "12", "text-anchor": "start",
    "stroke-width": "1",
}


def _derive(state: dict[str, Any], elem: ET.Element, sheet: TextStyles | None = None,
            chain: tuple | None = None) -> dict[str, Any] | None:
    """The inherited text state below elem, or None when elem and its subtree are not drawn."""
    own = _own_style(elem, sheet, chain)
    if own.get("display", "").lower() == "none":
        return None
    derived = dict(state)
    for key in ("visibility", "fill", "stroke", "fill-opacity", "stroke-opacity", "font-size", "text-anchor",
                "stroke-width"):
        if key in own and own[key].lower() != 'inherit':
            derived[key] = own[key]
    derived["opacity"] = state["opacity"] * _fraction(own.get("opacity"))
    return derived


def _font_size_zero(raw: str) -> bool:
    match = re.match(r"\s*([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)", raw or "")
    if not match:
        return False                       # keywords (small, larger) and the like
    try:
        return float(match.group(1)) <= 0
    except ValueError:
        return False


# a zero alpha, read only where one is written: a fourth comma-separated rgba()/hsla() argument or
# one after "/" (a three-argument rgba(0,0,0) is opaque), or a hex colour's last digits
ZERO_ALPHA = re.compile(r"^(?:rgba|hsla)\((?:[^,/]*,[^,/]*,[^,/]*,|[^/]*/)\s*0*(?:\.0*)?%?\s*\)$|^#(?:[0-9a-f]{3}0|[0-9a-f]{6}00)$")


def _no_paint(value: str | None) -> bool:
    """A paint that draws nothing: none, transparent, or a colour with a written zero alpha."""
    value = (value or "").strip().lower()
    return value in {"", "none", "transparent"} or bool(ZERO_ALPHA.match(value))


def _shown(state: dict[str, Any]) -> bool:
    return state["visibility"].lower() not in {"hidden", "collapse"} and state["opacity"] > 0


def _painted(state: dict[str, Any]) -> bool:
    """Whether text in this state draws: shown, a nonzero font size, and a fill or stroke paint."""
    if not _shown(state) or _font_size_zero(state["font-size"]):
        return False
    for paint in ("fill", "stroke"):
        if not _no_paint(state[paint]) and _fraction(state[f"{paint}-opacity"]) > 0:
            return True
    return False


def _stroked(state: dict[str, Any]) -> bool:
    """Whether a line in this state draws: shown, with a stroke paint of nonzero opacity and width."""
    if not _shown(state) or _no_paint(state["stroke"]) or _fraction(state["stroke-opacity"]) <= 0:
        return False
    width = _first_number(state["stroke-width"])
    return width is None or width > 0


def _font_px(state: dict[str, Any]) -> float:
    """The font size in user units, 16 when it is not a plain number."""
    size = _first_number(state.get("font-size"))
    return size if size and size > 0 else 16.0


GLYPH_JOIN_EM = 1.0      # positioned one-character runs this close along x (in em) are one label
GLYPH_BASELINE_EM = 0.5  # ... when their baselines differ by at most this much
GLYPH_RAISED_EM = 0.2    # a glyph raised by more than this (in em) is a superscript


def _joined_glyphs(runs: list[tuple[str, tuple[float, float], float, float, float]]
                   ) -> list[tuple[str, tuple[float, float], float, float]]:
    """Runs with each sequence of positioned single glyphs on one baseline (within
    GLYPH_BASELINE_EM, each under GLYPH_JOIN_EM right of the last) joined into one label, a
    raised glyph written after "^" (Matplotlib's mathtext writes "7.5725" and "x10^6" one
    positioned <tspan> per glyph). A joined label's anchor is its estimated centre, where the
    tick sits. Tick labels written as positioned runs far apart stay apart. Each label comes with
    its anchor, its estimated centre x (_centre_x) and half its estimated width (_half_width)."""
    out: list[tuple[str, tuple[float, float], float, float]] = []
    group: list[tuple[str, tuple[float, float], float, float, float]] = []

    def flush() -> None:
        if not group:
            return
        if len(group) == 1:
            out.append((group[0][0], group[0][1], group[0][3], group[0][4]))
        else:
            base_y, size = group[0][1][1], group[0][2]
            text, raised = "", False
            for content, (_, y), _, _, _ in group:
                up = y < base_y - GLYPH_RAISED_EM * size
                text += ("^" if up and not raised else "") + content
                raised = up
            first, last = group[0][1][0], group[-1][1][0]
            advance = (last - first) / (len(group) - 1)
            centre = (first + last + advance) / 2
            out.append((text, (centre, base_y), centre, (last - first + advance) / 2))
        group.clear()

    for content, anchor, size, centre, half in runs:
        if group:
            previous, (px, py), em = group[-1][0], group[-1][1], group[-1][2]
            if (len(previous) == 1 and abs(anchor[1] - py) <= GLYPH_BASELINE_EM * em
                    and 0 < anchor[0] - px <= GLYPH_JOIN_EM * em):
                group.append((content, anchor, size, centre, half))
                continue
            flush()
        if len(content) == 1:
            group.append((content, anchor, size, centre, half))
        else:
            out.append((content, anchor, centre, half))
    flush()
    return out


GLYPH_WIDTH_EM = 0.55    # an average glyph's advance, for a label's estimated width


def _half_width(content: str, xs: list[float], size: float) -> float:
    """Half a label's estimated width: from its per-glyph x list (the glyphs from the first x to
    one advance past the last listed), else GLYPH_WIDTH_EM per character."""
    count = len(content)
    if len(xs) >= 2 and count >= 2:
        listed = min(len(xs), count)
        advance = (xs[listed - 1] - xs[0]) / (listed - 1)
        return ((xs[listed - 1] - xs[0]) + advance * (count - listed + 1)) / 2
    return GLYPH_WIDTH_EM * size * count / 2


def _centre_x(content: str, anchor_x: float, xs: list[float], size: float, text_anchor: str) -> float:
    """Where a label's middle is drawn: from its per-glyph x list when it has one (the glyphs
    from the first x to one advance past the last listed), else from its text-anchor and an
    estimated width of GLYPH_WIDTH_EM per character. A tick sits under that middle whether the
    label is anchored there or was centred by hand."""
    count = len(content)
    if len(xs) >= 2 and count >= 2:
        listed = min(len(xs), count)
        advance = (xs[listed - 1] - xs[0]) / (listed - 1)
        return xs[0] + ((xs[listed - 1] - xs[0]) + advance * (count - listed + 1)) / 2
    width = GLYPH_WIDTH_EM * size * count
    anchor = (text_anchor or "start").strip().lower()
    return anchor_x + {"middle": 0.0, "end": -width / 2}.get(anchor, width / 2)


def _text_runs(top: ET.Element, top_state: dict[str, Any], sheet: TextStyles | None = None,
               top_chain: tuple | None = None) -> list[tuple[str, tuple[float, float]]]:
    """What one <text> element draws: its own text, its inline children and their tails, as
    runs with their anchors in the element's coordinates. A child with its own x or y (a
    positioned <tspan>, as a ruler written in one <text> uses) starts a new run there; one with
    a large relative offset starts a run after the preceding text. Positioned glyphs join
    into one label (_joined_glyphs)."""
    runs: list[tuple[list[str], tuple[float, float], float, list[float], str]] = [
        ([], _anchor(top), _font_px(top_state), _x_list(top), top_state.get("text-anchor", "start"))]
    stack: list[tuple[str, Any, Any, Any]] = [("enter", top, top_state, top_chain)]
    while stack:
        kind, item, state, chain = stack.pop()
        if kind == "run":
            xpos, ypos, delta, rise, size, xs, text_anchor = item
            pieces, previous, font, old_xs, _ = runs[-1]
            if xpos is None:
                xpos = previous[0] + 2 * _half_width(''.join(pieces).strip(), old_xs, font)
            if ypos is None:
                ypos = previous[1]
            runs.append(([], (xpos + delta, ypos + rise), size, xs, text_anchor))
            continue
        if kind == "string":
            if state is not None and _painted(state):
                runs[-1][0].append(item)
            continue
        if state is None:
            continue
        if _painted(state):
            runs[-1][0].append(item.text or "")
        for child in reversed(list(item)):
            stack.append(("string", child.tail or "", state, None))
            if _local(child.tag) in INLINE_TEXT:
                child_chain = (_descriptor(child), chain)
                child_state = _derive(state, child, sheet, child_chain)
                stack.append(("enter", child, child_state, child_chain))
                x, y = _first_number(child.get("x")), _first_number(child.get("y"))
                delta = _first_number(child.get('dx')) or 0
                rise = _first_number(child.get('dy')) or 0
                if (x is not None or y is not None or abs(delta) >= _font_px(state)
                        or (delta and re.fullmatch(r'[\d,. ]+', child.text or ''))):
                    run_state = child_state or state
                    stack.append(("run", (x, y, delta, rise, _font_px(run_state), _x_list(child),
                                          run_state.get("text-anchor", "start")), None, None))
                elif "dx" in child.attrib or "dy" in child.attrib:
                    stack.append(("string", " ", state, None))
    # XML white space collapses as SVG lays text out; thin and no-break spaces stay.
    out = []
    for pieces, anchor, size, xs, text_anchor in runs:
        content = re.sub(r"[ \t\r\n]+", " ", "".join(pieces)).strip(" ")
        if content:
            out.append((content, anchor, size, _centre_x(content, anchor[0], xs, size, text_anchor),
                        _half_width(content, xs, size)))
    return _joined_glyphs(out)


def _x_list(elem: ET.Element) -> list[float]:
    """An element's x attribute as a list of numbers (one per glyph when it lists several)."""
    try:
        return _float_values(elem.get("x", "")) if elem.get("x") else []
    except ValueError:
        return []


def _first_number(raw: str | None) -> float | None:
    match = re.match(r"\s*([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)", raw or "")
    return float(match.group(1)) if match else None


def _anchor(elem: ET.Element) -> tuple[float, float]:
    """Where a <text> element starts: its own x/y, else its first positioned <tspan>'s."""
    x, y = _first_number(elem.get("x")), _first_number(elem.get("y"))
    if x is None:
        for child in elem.iter():
            if _local(child.tag) == "tspan" and _first_number(child.get("x")) is not None:
                x = _first_number(child.get("x"))
                if y is None:
                    y = _first_number(child.get("y"))
                break
    return ((x or 0.0) + (_first_number(elem.get('dx')) or 0),
            (y or 0.0) + (_first_number(elem.get('dy')) or 0))


def rendered_text(root: ET.Element, centred: bool = False, half_widths: list[float] | None = None,
                  marks: list[tuple[float, float, float]] | None = None, paint=None,
                  shapes=None) -> list[tuple[str, tuple[float, float] | None]]:
    """Every drawn text run (a <text> element, or a positioned <tspan> in it) and its anchor in
    root user units, or with centred its estimated middle (_centre_x) on the anchor's baseline
    (None when a transform on its way cannot be read), in document order; half_widths, when
    given, receives each run's estimated half-width in root units. Elements in another XML
    namespace than SVG's are not drawn. marks, when given, receives the ruler's tick marks the
    same walk finds: every vertical <line> drawn (_stroked) under the same styles, stylesheet
    included, as (x, top, bottom) in root user units (mark_rulers)."""
    items: list[tuple[str, tuple[float, float] | None]] = []
    sheet = TextStyles(root)
    stack: list[tuple[ET.Element, dict[str, Any], tuple | None, tuple | None]] = [(root, TEXT_ROOT_STATE, IDENTITY, None)]
    while stack:
        elem, state, matrix, parent_chain = stack.pop()
        tag = _local(elem.tag)
        if not tag or tag in NOT_RENDERED or (elem.tag.startswith("{") and not elem.tag.startswith(SVG_NAMESPACE)):
            continue
        chain = (_descriptor(elem), parent_chain)
        derived = _derive(state, elem, sheet, chain)
        if derived is None:
            continue
        if matrix is not None:
            try:
                matrix = _compose_transform(matrix, _element_transform(elem, elem is root))
            except (ValueError, OverflowError):
                matrix = None
        if tag == "text":
            for content, anchor, centre, half in _text_runs(elem, derived, sheet, chain):
                if paint:
                    if matrix is None:
                        continue
                    size = _font_px(derived)
                    bounds = bounding_box([(pos, level) for pos in (centre - half, centre + half)
                                           for level in (anchor[1] - size, anchor[1] + 0.2 * size)], matrix)
                    if not paint.readable(bounds):
                        continue
                if half_widths is not None:
                    half_widths.append(half * math.hypot(matrix[0], matrix[1]) if matrix is not None else 0.0)
                position = None
                if matrix is not None:
                    try:
                        position = _transform_points([(centre, anchor[1]) if centred else anchor], matrix)[0]
                    except (ValueError, OverflowError):
                        position = None
                items.append((content, position))
            continue
        if shapes is not None and tag in GRAPHICAL_TAGS and matrix is not None and _shown(derived):
            bounds = shape_box(elem, tag, matrix)
            if bounds:
                shapes[elem] = bounds
        if tag == "line" and marks is not None and matrix is not None and _stroked(derived):
            try:
                ends = [(_length(elem.get(f"x{k}")) or 0.0, _length(elem.get(f"y{k}")) or 0.0) for k in (1, 2)]
                (x1, y1), (x2, y2) = _transform_points(ends, matrix)
            except (ValueError, OverflowError):
                continue
            if abs(x1 - x2) <= POSITION_TOLERANCE and y1 != y2:
                mark = ((x1 + x2) / 2, min(y1, y2), max(y1, y2))
                if not paint or paint.marked(*mark):
                    marks.append(mark)
            continue
        if tag not in GRAPHICAL_TAGS:
            stack.extend((child, derived, matrix, chain) for child in reversed(list(elem)))
    return items


def rendered_labels(root: ET.Element) -> list[str]:
    """The text of every drawn label (a <text> or a positioned <tspan>), in document order."""
    return [content for content, _ in rendered_text(root)]


# ---------------------------------------------------------------- coordinates

# A whole number: not continuing a word or a decimal, and taken whole ("7572000bp" is 7572000;
# v1.1's letter lookarounds backtracked to 757200 there).
INTEGER = re.compile(r"(?<![\w.])\d{4,}(?!\d)")
WITH_UNIT = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s*(kbp|kb|mbp|mb)(?![a-z])", re.IGNORECASE)
BRACKETED_UNIT = re.compile(r"[(\[]\s*(kbp|kb|mbp|mb)\s*[)\]]", re.IGNORECASE)
SUPERSCRIPTS = str.maketrans("⁰¹²³⁴⁵⁶⁷⁸⁹⁺", "0123456789+")
SCALE_LABEL = re.compile(
    r"^(?:[x×✕]\s*)?(?:1(?:\.0+)?e\+?0*(\d{1,2})|10\s*\^?\s*\{?\s*\+?(\d{1,2})\s*\}?)$",
    re.IGNORECASE,
)
BARE_NUMBER = re.compile(r"^[+-]?(?:\d+(?:\.\d*)?|\.\d+)$")
# "7.575 M" (Matplotlib's EngFormatter), "7,575k": a k or M directly after a number.
WITH_SUFFIX = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)\s?([kKM])(?!\w)")
SCIENTIFIC = re.compile(r"(?<![\w.])(\d+(?:\.\d+)?)[eE]\+?0*(\d{1,2})(?![\w.])")
SUFFIX_FACTOR = {"k": 1_000, "K": 1_000, "M": 1_000_000}
# A no-break, thin or narrow no-break space (U+00A0, U+2009, U+202F) as a thousands separator.
THIN_SEPARATOR = re.compile(r"(?<=\d)[\u00a0\u2009\u202f](?=\d{3}(?!\d))")
SPACED_NUMBER = re.compile(r"^\s*\d{1,3}(?: \d{3})+\s*$")       # a label that is only "7 575 000"


def _plain(label: str) -> str:
    """The label with thousands separators (commas, thin and no-break spaces; plain spaces in a
    label that is only a space-grouped number) removed."""
    if SPACED_NUMBER.match(label):
        label = label.replace(" ", "")
    return THIN_SEPARATOR.sub("", label).replace(",", "")
UNIT_FACTOR = {"kb": 1_000, "kbp": 1_000, "mb": 1_000_000, "mbp": 1_000_000,
               "kilobase": 1_000, "kilobases": 1_000, "megabase": 1_000_000, "megabases": 1_000_000}


UNIT_ALONE = re.compile(r"^\s*[(\[]?\s*(kbp|kb|mbp|mb)\s*[)\]]?\s*$", re.IGNORECASE)   # "Mb" written alone
AXIS_WORD = re.compile(r"\b(?:positions?|coordinates?|genomic|chr17|chromosome|locus)\b", re.IGNORECASE)
UNIT_WORD = re.compile(r"(?<![\w.])(kbp|kb|mbp|mb|kilobases?|megabases?)(?!\w)", re.IGNORECASE)
# A power-of-ten factor in a position-axis title: "x10^6", "10^6", "1e6" or "millions" (a
# superscript exponent is read as "^" and its digits first).
TITLE_SCALE = re.compile(r"[x×✕]\s*10\s*\^\s*\{?\s*\+?(\d)\s*\}?|(?<![\w.^])10\s*\^\s*\{?\s*\+?(\d)\s*\}?"
                         r"|(?<![\w.])1(?:\.0+)?e\+?0*(\d)(?![\w.])|\b(millions?)\b", re.IGNORECASE)
SUPERSCRIPT_RUN = re.compile(r"[⁰¹²³⁴⁵⁶⁷⁸⁹⁺]+")


def _title_units(label: str) -> set[int]:
    """A kb/Mb (kilobase/megabase) unit or a power-of-ten factor named in a position-axis title
    ("chr17 position in Mb", "chr17 position (hg19 Mb)", "Genomic coordinate (GRCh37 Mb)",
    "chr17 position (x10^6 bp)", "(1e6 bp)", "(millions of bp)"): the label names a position
    axis, and a unit word stands anywhere except directly after a standalone number, digits not
    preceded by a letter (so "19.26 kb" is a quantity, while "hg19 Mb" is a unit). Each unit word
    looks back over its own white space and number only, so a long label costs linear time."""
    if not AXIS_WORD.search(label):
        return set()
    found = set()
    powers = SUPERSCRIPT_RUN.sub(lambda run: "^" + run.group(0).translate(SUPERSCRIPTS), label)
    for match in TITLE_SCALE.finditer(powers):
        exponent = 6 if match.group(4) else int(match.group(1) or match.group(2) or match.group(3))
        if 3 <= exponent <= 9:
            found.add(10 ** exponent)
    for match in UNIT_WORD.finditer(label):
        index = match.start() - 1
        while index >= 0 and label[index].isspace():
            index -= 1
        last = index
        while index >= 0 and (label[index].isdigit() or label[index] in ".,"):
            index -= 1
        number = last >= 0 and label[last].isdigit()
        if number and (index < 0 or not label[index].isalpha()):
            continue
        found.add(UNIT_FACTOR[match.group(1).lower()])
    return found


def axis_factors(labels: list[str]) -> set[int]:
    """Axis-wide units written as text: a scale multiplier label, a bracketed kb/Mb unit, or a
    kb/Mb unit named in a position-axis title."""
    factors: set[int] = set()
    for label in labels:
        plain = _plain(label)
        factors.update(UNIT_FACTOR[unit.lower()] for unit in BRACKETED_UNIT.findall(plain))
        factors.update(_title_units(label))
        alone = UNIT_ALONE.match(plain)
        if alone:
            factors.add(UNIT_FACTOR[alone.group(1).lower()])
        scale = SCALE_LABEL.match(plain.translate(SUPERSCRIPTS).replace(" ", ""))
        if scale:
            exponent = int(scale.group(1) or scale.group(2))
            if 3 <= exponent <= 9:
                factors.add(10 ** exponent)
    return factors


NUMBER_MAX_CHARS = 20    # a written number longer than this is no position (and would overflow)


def _scaled(number: str, factor: int) -> int | None:
    return round(float(number) * factor) if len(number) <= NUMBER_MAX_CHARS else None


def label_values(label: str, factors: set[int]) -> set[int]:
    """Genomic positions one label writes (see the module docstring)."""
    plain = _plain(label)
    values = {_scaled(token, 1) for token in INTEGER.findall(plain)}
    for number, unit in WITH_UNIT.findall(plain):
        values.add(_scaled(number, UNIT_FACTOR[unit.lower()]))
    for number, suffix in WITH_SUFFIX.findall(plain):
        values.add(_scaled(number, SUFFIX_FACTOR[suffix]))
    for number, exponent in SCIENTIFIC.findall(plain):
        values.add(_scaled(number, 10 ** int(exponent)))
    if BARE_NUMBER.match(plain.strip()):
        values.update(_scaled(plain.strip(), factor) for factor in factors)
    values.discard(None)
    return values


def offset_labels(items):
    offsets = {round(float(_plain(text))) for text, _ in items
               if re.fullmatch(r'\+[\d.]+(?:[eE]\+?\d+)?', _plain(text))
               and re.fullmatch(NUMBER, _plain(text)) and 1e6 < float(_plain(text)) < 1e8}
    if len(offsets) != 1:
        return items
    offset = offsets.pop()
    out = []
    for text, position in items:
        value = _plain(text).replace('−', '-')
        if BARE_NUMBER.fullmatch(value) and START <= float(value) + offset <= END:
            text = str(round(float(value)) + offset)
        out.append((text, position))
    return out


RULER_ROW_TOLERANCE = 0.5     # user units: tick labels whose anchors' y differ by this share a row
RULER_ROW_MIN = 3


def _rows_of_ticks(items: list[tuple[str, tuple[float, float] | None]]) -> list[list[tuple[float, float, int]]]:
    """The labels that each write exactly one in-window position, as (y, x, position), grouped
    into rows whose anchors' y lie within RULER_ROW_TOLERANCE."""
    factors = axis_factors([content for content, _ in items])
    ticks = []
    for content, position in items:
        values = {v for v in label_values(content, factors) if START <= v <= END}
        if position is not None and len(values) == 1:
            ticks.append((position[1], position[0], values.pop()))
    ticks.sort()
    rows, row = [], []
    for tick in ticks:
        if row and tick[0] - row[0][0] > RULER_ROW_TOLERANCE:
            rows.append(row)
            row = []
        row.append(tick)
    if row:
        rows.append(row)
    return rows


def _residual_share(ticks: list[tuple[float, int]]) -> float:
    """How far the tick labels' least-squares line misses the furthest of them, as a share of the
    span it maps (infinite without a fit)."""
    fit = ruler_fit(ticks)
    if fit is None or fit[1] == 0:
        return math.inf
    return max(abs(fit[0] + fit[1] * value - x) for x, value in ticks) / (abs(fit[1]) * (END - START + 1))


def _fits_ruler(ticks: list[tuple[float, int]]) -> bool:
    """Whether tick labels lie on a ruler: their least-squares line misses none by more than
    CHAIN_RESIDUAL of the span it maps (honest rulers miss by up to 3.5 %)."""
    return _residual_share(ticks) <= CHAIN_RESIDUAL


def _monotone(ordered: list[tuple[float, int]]) -> bool:
    """Whether tick labels in x order have positions that rise or fall strictly along x."""
    steps = [(right[0] > left[0], right[1] - left[1]) for left, right in zip(ordered, ordered[1:])]
    return all(apart and step > 0 for apart, step in steps) or all(apart and step < 0 for apart, step in steps)


def ruler_readings(ordered: list[tuple[float, int]]) -> list[list[tuple[float, int]]]:
    """The rulers a row or chain of tick labels (x order) draws: itself, when at least
    RULER_ROW_MIN labels rise or fall strictly along x and lie on a ruler line (_fits_ruler), and
    the same without its lowest and highest position when at least RULER_ROW_MIN labels remain
    that do, because end labels kept inside the plot sit off their positions, even past their
    neighbours, while the ticks between them are exact (ruler_end_labels_clamped_w800_5kb)."""
    out = [ordered] if len(ordered) >= RULER_ROW_MIN and _monotone(ordered) and _fits_ruler(ordered) else []
    if len(ordered) >= RULER_ROW_MIN + 2:
        values = sorted(value for _, value in ordered)
        inner = [tick for tick in ordered if values[0] < tick[1] < values[-1]]
        if len(inner) >= RULER_ROW_MIN and _monotone(inner) and _fits_ruler(inner):
            out.append(inner)
    return out


def tick_rows(items: list[tuple[str, tuple[float, float] | None]]) -> list[list[tuple[float, int]]]:
    """The rulers each row of tick labels on one baseline draws (ruler_readings), as (x, position)
    in x order."""
    return [reading for row in _rows_of_ticks(items) for reading in ruler_readings(sorted((x, value) for _, x, value in row))]


CHAIN_X_STEP = 0.5        # user units: labels closer than this in x are one column, not a chain
CHAIN_RESIDUAL = 0.05     # of the span a ruler maps: a row or chain whose fit misses a label by more is none


def _longest_chain(points: list[tuple[float, int]]) -> list[tuple[float, int]]:
    """The longest run of labels whose positions rise strictly as x does (by more than
    CHAIN_X_STEP), by patience sorting: O(n log n)."""
    ordered = sorted(points, key=lambda point: (round(point[0] / CHAIN_X_STEP), -point[1]))
    tails: list[int] = []
    tail_index: list[int] = []
    previous = [-1] * len(ordered)
    for index, (_, value) in enumerate(ordered):
        place = bisect.bisect_left(tails, value)
        if place:
            previous[index] = tail_index[place - 1]
        if place == len(tails):
            tails.append(value)
            tail_index.append(index)
        else:
            tails[place] = value
            tail_index[place] = index
    chain, index = [], tail_index[-1] if tail_index else -1
    while index >= 0:
        chain.append(ordered[index])
        index = previous[index]
    return chain[::-1]


def ruler_chain(items: list[tuple[str, tuple[float, float] | None]]) -> list[list[tuple[float, int]]]:
    """The rulers read regardless of baseline (a staggered ruler): the longest chain of labels that
    each write one in-window position, x rising or falling strictly with position (labels in one
    column are no chain), read as a row is (ruler_readings: at least RULER_ROW_MIN labels whose
    least-squares fit misses none by more than CHAIN_RESIDUAL of the span it maps); as (x,
    position) in x order."""
    points = [(x, value) for row in _rows_of_ticks(items) for _, x, value in row]
    best: list[tuple[float, int]] = []
    for sign in (1, -1):
        chain = [(x, sign * value) for x, value in _longest_chain([(x, sign * value) for x, value in points])]
        if len(chain) > len(best):
            best = chain
    return ruler_readings(best)


def rulers(items: list[tuple[str, tuple[float, float] | None]]) -> list[list[tuple[float, int]]]:
    """Every ruler the labels draw: those of each row of tick labels on one baseline (tick_rows)
    and of the longest chain across baselines (ruler_chain)."""
    return tick_rows(items) + ruler_chain(items)


def ruler_row(items: list[tuple[str, tuple[float, float] | None]]) -> tuple[str, list[tuple[float, int]] | None]:
    """The direction the rendered ruler runs, "forward", "reversed" or "either" when no ruler row
    decides it, and the deciding row's (x, position) ticks. The ruler row is the largest set of
    labels that each write exactly one in-window position and share one baseline (anchor y within
    RULER_ROW_TOLERANCE), with at least RULER_ROW_MIN labels; its positions must rise or fall
    strictly along x. Position notes elsewhere (a TSS or peak listed at the left) do not count.
    With no such row, or with two largest rows that disagree or a row that is not monotone, the
    ruler chain across baselines decides (_chain_direction: a staggered ruler), and without one
    both directions are read."""
    rows = _rows_of_ticks(items)
    size = max((len(row) for row in rows), default=0)
    if size < RULER_ROW_MIN:
        return _chain_direction(items), None
    found = {}
    for row in rows:
        if len(row) != size:
            continue
        ordered = sorted((x, value) for _, x, value in row)
        steps = [(right[0] > left[0], right[1] - left[1]) for left, right in zip(ordered, ordered[1:])]
        if all(apart and step > 0 for apart, step in steps):
            found.setdefault("forward", ordered)
        elif all(apart and step < 0 for apart, step in steps):
            found.setdefault("reversed", ordered)
        else:
            found["either"] = None
    if len(found) != 1 or "either" in found:
        return _chain_direction(items), None
    (direction, ordered), = found.items()
    return direction, ordered


def _chain_direction(items: list[tuple[str, tuple[float, float] | None]]) -> str:
    """The direction of the ruler read across baselines (ruler_chain), when no row decides it:
    "forward" when its positions rise along x, "reversed" when they fall, "either" with no
    chain that is a ruler."""
    chains = ruler_chain(items)
    if not chains:
        return "either"
    chain = chains[0]
    return "forward" if chain[-1][1] > chain[0][1] else "reversed"


def ruler_direction(items: list[tuple[str, tuple[float, float] | None]]) -> str:
    """The direction ruler_row() finds."""
    return ruler_row(items)[0]


def ruler_fit(row: list[tuple[float, int]] | None) -> tuple[float, float] | None:
    """The ruler row's least-squares line x = intercept + slope * position, or None."""
    if not row:
        return None
    count = len(row)
    mean_v = sum(value for _, value in row) / count
    mean_x = sum(x for x, _ in row) / count
    spread = sum((value - mean_v) ** 2 for _, value in row)
    if spread <= 0:
        return None
    slope = sum((value - mean_v) * (x - mean_x) for x, value in row) / spread
    return mean_x - slope * mean_v, slope


END_LABEL_SHARE = 0.005   # of the span: a row whose fit misses its labels by less maps as drawn


def reading_fit(row: list[tuple[float, int]] | None) -> tuple[float, float] | None:
    """The one fit the ruler-mapped readings use (padding trim, interval reading): the ruler row's,
    or, when the row without its lowest and highest position is a ruler (ruler_readings) and the
    row's fit misses its labels by END_LABEL_SHARE of the span more than that one does, the inner
    labels' fit, since end labels kept inside the plot pull the row's line
    (fixed700_centres_clamped_end_labels_w800). One fit, so no drawing gains a second mapping."""
    if not row:
        return None
    inner = [reading for reading in ruler_readings(row) if len(reading) < len(row)]
    if inner and _residual_share(row) > _residual_share(inner[0]) + END_LABEL_SHARE:
        return ruler_fit(inner[0])
    return ruler_fit(row)


def locus_span(row: list[tuple[float, int]] | None) -> tuple[float, float, float] | None:
    """Where the locus lies in x by the ruler row's least-squares mapping x = a + b * position:
    (low, high, tolerance), the tolerance SPAN_TOLERANCE of the span plus the fit's largest
    residual; None without a ruler row."""
    if not row:
        return None
    count = len(row)
    mean_v = sum(value for _, value in row) / count
    mean_x = sum(x for x, _ in row) / count
    spread = sum((value - mean_v) ** 2 for _, value in row)
    if spread <= 0:
        return None
    slope = sum((value - mean_v) * (x - mean_x) for x, value in row) / spread
    intercept = mean_x - slope * mean_v
    residual = max(abs(intercept + slope * value - x) for x, value in row)
    low, high = sorted((intercept + slope * START, intercept + slope * END))
    return low, high, SPAN_TOLERANCE * (high - low) + residual


def coordinate_check(items: list[tuple[str, tuple[float, float] | None]]) -> tuple[bool, str]:
    """The instruction's locus label and ruler: chr17 named; both locus ends written (each within
    5 bp, in any rendered label); and a ruler of at least three distinct in-locus positions, each
    from a label that writes exactly one in-window position (a tick: the locus label's two ends,
    written in one label, are not ruler ticks), drawn as a ruler (rulers(): a row on one baseline
    or a chain whose x follows the positions), so position notes listed in a column are none."""
    labels = [content for content, _ in items]
    if CHROM.lower() not in " ".join(labels).lower():
        return False, f"no rendered label names {CHROM}"
    factors = axis_factors(labels)
    values: set[int] = set()
    for content, _ in items:
        values |= label_values(content, factors)
    ticks: set[int] = max(({value for _, value in ruler} for ruler in rulers(items)), key=len, default=set())
    has_start = any(abs(value - START) <= 5 for value in values)
    has_end = any(abs(value - END) <= 5 for value in values)
    if len(ticks) >= 3 and has_start and has_end:
        return True, f"{CHROM}, both locus ends and {len(ticks)} ruler positions in the locus"
    missing = []
    if len(ticks) < 3:
        missing.append(f"a ruler of {len(ticks)} position(s) in the locus, 3 needed")
    if not (has_start and has_end):
        missing.append("locus end(s) " + ", ".join(
            f"{end:,}" for end, ok in ((START, has_start), (END, has_end)) if not ok) + " not written")
    return False, "; ".join(missing)


def provenance_check(labels: list[str]) -> tuple[bool, str]:
    lowered = re.sub(r"[\s-]+", " ", " ".join(labels)).lower()
    if re.search(r'\b(ucsc|igv|washu|hg19|grch37)\b', lowered):
        return True, "browser or build provenance is rendered"
    return False, "no rendered genome-browser or hg19 provenance"


# ---------------------------------------------------------------- signal geometry (v1.1's parser)

def _float_values(value: str) -> list[float]:
    if re.sub(NUMBER, "", value).strip(" \t\r\n,") or re.search(r",\s*,|^\s*,|,\s*$", value):
        raise ValueError("invalid SVG number list")
    values = [float(raw) for raw in re.findall(NUMBER, value)]
    if not all(math.isfinite(number) and abs(number) <= 1e12 for number in values):
        raise ValueError("nonfinite or excessive SVG coordinate")
    return values


def _compose_transform(parent: tuple, local: tuple) -> tuple:
    pa, pb, pc, pd, pe, pf = parent
    la, lb, lc, ld, le, lf = local
    result = (
        pa * la + pc * lb, pb * la + pd * lb, pa * lc + pc * ld, pb * lc + pd * ld,
        pa * le + pc * lf + pe, pb * le + pd * lf + pf,
    )
    if not all(math.isfinite(value) and abs(value) <= 1e12 for value in result):
        raise ValueError("invalid composed SVG transform")
    return result


def _parse_transform(raw: str) -> tuple:
    matrix = IDENTITY
    cursor = 0
    for match in re.finditer(r"([A-Za-z]+)\s*\(([^()]*)\)", raw):
        if raw[cursor:match.start()].strip(" \t\r\n,"):
            raise ValueError("invalid SVG transform")
        name, arguments = match.groups()
        values = _float_values(arguments)
        if name == "matrix" and len(values) == 6:
            local = tuple(values)
        elif name == "translate" and len(values) in {1, 2}:
            local = (1, 0, 0, 1, values[0], values[1] if len(values) == 2 else 0)
        elif name == "scale" and len(values) in {1, 2}:
            local = (values[0], 0, 0, values[-1], 0, 0)
        elif name == "rotate" and len(values) in {1, 3}:
            angle = math.radians(values[0])
            cosine, sine = math.cos(angle), math.sin(angle)
            local = (cosine, sine, -sine, cosine, 0, 0)
            if len(values) == 3:
                center_x, center_y = values[1:]
                local = _compose_transform(
                    (1, 0, 0, 1, center_x, center_y),
                    _compose_transform(local, (1, 0, 0, 1, -center_x, -center_y)),
                )
        elif name in {"skewX", "skewY"} and len(values) == 1:
            tangent = math.tan(math.radians(values[0]))
            local = (1, 0, tangent, 1, 0, 0) if name == "skewX" else (1, tangent, 0, 1, 0, 0)
        else:
            raise ValueError("unsupported SVG transform")
        matrix = _compose_transform(matrix, local)
        cursor = match.end()
    if raw[cursor:].strip(" \t\r\n,"):
        raise ValueError("invalid SVG transform")
    return matrix


def _css_transform(raw: str) -> tuple:
    """A CSS transform value (translate(60px, 0), rotate(90deg)) as a matrix; units other than
    px and deg cannot be resolved here and raise."""
    raw = re.sub(r"(?<=\d)(?:px|deg)\b", "", raw)
    return IDENTITY if raw.strip().lower() == "none" else _parse_transform(raw)


def _length(raw: str | None) -> float | None:
    match = re.fullmatch(r"\s*([+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?)\s*(?:px)?\s*", raw or "")
    return float(match.group(1)) if match else None


def _viewport(elem: ET.Element) -> tuple:
    """A nested <svg>'s own viewport: its x and y, and its viewBox fitted into its width and
    height as preserveAspectRatio says (default xMidYMid meet, also for an empty or unreadable
    value); without both a readable viewBox and a numeric size, only the x and y offset, as a
    browser ignores a viewBox it cannot parse."""
    x, y = _length(elem.get("x")) or 0.0, _length(elem.get("y")) or 0.0
    box = _view_box(elem)
    width, height = _length(elem.get("width")), _length(elem.get("height"))
    if len(box) != 4 or box[2] <= 0 or box[3] <= 0 or not width or not height:
        return (1, 0, 0, 1, x, y)
    scale_x, scale_y = width / box[2], height / box[3]
    aspect = (elem.get("preserveAspectRatio") or "").split() or ["xMidYMid", "meet"]
    if aspect[0] != "none":
        scale_x = scale_y = (max if len(aspect) > 1 and aspect[1] == "slice" else min)(scale_x, scale_y)
        shift = {"Min": 0.0, "Mid": 0.5, "Max": 1.0}
        align = aspect[0]
        x += (width - box[2] * scale_x) * shift.get(align[1:4], 0.5)
        y += (height - box[3] * scale_y) * shift.get(align[5:8], 0.5)
    return (scale_x, 0, 0, scale_y, x - box[0] * scale_x, y - box[1] * scale_y)


def _view_box(elem: ET.Element) -> list[float]:
    """An element's viewBox as four numbers, or [] when it has none or one that does not parse
    (units such as px or %, a keyword, stray punctuation): a browser then ignores it."""
    try:
        return _float_values(elem.get("viewBox", "")) if elem.get("viewBox") else []
    except ValueError:
        return []


def _element_transform(elem: ET.Element, root: bool = False) -> tuple:
    """The element's own coordinate change, as a renderer applies it: a nested <svg>'s viewport,
    then its transform, where a CSS transform in its style overrides the attribute."""
    local = _viewport(elem) if _local(elem.tag) == "svg" and not root else IDENTITY
    css = re.search(r"(?:^|;)\s*transform\s*:\s*([^;]+)", elem.get("style", ""))
    own = _css_transform(css.group(1)) if css else _parse_transform(elem.get("transform", ""))
    return _compose_transform(local, own)


def _transform_points(points: list[tuple[float, float]], matrix: tuple) -> list[tuple[float, float]]:
    scale_x, shear_y, shear_x, scale_y, offset_x, offset_y = matrix
    result = [
        (scale_x * xpos + shear_x * ypos + offset_x, shear_y * xpos + scale_y * ypos + offset_y)
        for xpos, ypos in points
    ]
    if not all(math.isfinite(value) and abs(value) <= 1e12 for point in result for value in point):
        raise ValueError("invalid transformed SVG coordinate")
    return result


def bounding_box(points, matrix):
    columns, rows = zip(*_transform_points(points, matrix))
    return min(columns), min(rows), max(columns), max(rows)


def shape_box(elem, tag, matrix):
    def attr(name):
        return _length(elem.get(name)) or 0

    try:
        if tag == 'rect':
            points = [(col, row) for col in (attr('x'), attr('x') + attr('width'))
                      for row in (attr('y'), attr('y') + attr('height'))]
        elif tag == 'line':
            points = [(attr('x1'), attr('y1')), (attr('x2'), attr('y2'))]
        elif tag in {'ellipse', 'circle'}:
            points = [(attr('cx') + sign * (attr('r') or attr('rx')),
                       attr('cy') + sign * (attr('r') or attr('ry'))) for sign in (-1, 1)]
        elif tag == 'path':
            points = [point for path in _path_contours(elem.get('d', '')) for point in path]
        else:
            coords = _float_values(elem.get('points', ''))
            points = list(zip(coords[::2], coords[1::2]))
        return bounding_box(points, matrix) if points else None
    except (ValueError, OverflowError):
        return None


def _path_contours(raw: str) -> list[list[tuple[float, float]]]:
    """Parse linear SVG subpaths without connecting separate moveto commands."""
    token_pattern = rf"{NUMBER}|[MmLlHhVvZz]"
    if re.sub(token_pattern, "", raw).strip(" \t\r\n,") or re.search(
        r",\s*,|^\s*,|,\s*$|[MmLlHhVvZz]\s*,|,\s*[MmLlHhVvZz]", raw
    ):
        raise ValueError("unsupported or malformed SVG path")
    tokens = re.findall(token_pattern, raw)
    contours = []
    points: list[tuple[float, float]] = []
    position = (0.0, 0.0)
    command = ""
    cursor = 0
    while cursor < len(tokens):
        if tokens[cursor].isalpha():
            command = tokens[cursor]
            cursor += 1
            if command.upper() == "Z":
                if not points:
                    raise ValueError("closepath without moveto")
                position = points[0]
                contours.append(points + [position])
                points = []
                command = ""
                continue
        if not command or (not points and command.upper() != "M"):
            raise ValueError("path must start with moveto")
        count = 1 if command.upper() in {"H", "V"} else 2
        arguments = tokens[cursor:cursor + count]
        if len(arguments) != count or any(token.isalpha() for token in arguments):
            raise ValueError("incomplete SVG path command")
        values = _float_values(" ".join(arguments))
        cursor += count
        if command.upper() == "M" and points:
            contours.append(points)
            points = []
        if command.upper() == "H":
            position = (values[0] + (position[0] if command.islower() else 0), position[1])
        elif command.upper() == "V":
            position = (position[0], values[0] + (position[1] if command.islower() else 0))
        else:
            position = tuple(
                value + (previous if command.islower() else 0)
                for value, previous in zip(values, position)
            )
        points.append(position)
        if command.upper() == "M":
            command = "l" if command.islower() else "L"
    if points:
        contours.append(points)
    return contours


def _signal_contour(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Return a monotone signal boundary, excluding an area plot's baseline closure."""
    if len(points) < 2:
        return []
    if points[0] == points[-1]:
        points = points[:-1]
    min_x = min(point[0] for point in points)
    max_x = max(point[0] for point in points)
    min_y = min(point[1] for point in points)
    max_y = max(point[1] for point in points)
    for baseline in (min_y, max_y):
        off_baseline = next(
            (index for index, point in enumerate(points)
             if not math.isclose(point[1], baseline, abs_tol=1e-7)),
            None,
        )
        if off_baseline is None:
            continue
        rotated = points[off_baseline:] + points[:off_baseline]
        start = 0
        for end in range(len(rotated) + 1):
            if end < len(rotated) and math.isclose(rotated[end][1], baseline, abs_tol=1e-7):
                continue
            baseline_x = {point[0] for point in rotated[start:end]}
            if min_x in baseline_x and max_x in baseline_x:
                points = rotated[end - 1:] + rotated[:start + 1]
                break
            start = end + 1
    if points[0][0] > points[-1][0]:
        points = points[::-1]
    while len(points) > 1 and points[0][0] == points[1][0]:
        points = points[1:]
    while len(points) > 1 and points[-1][0] == points[-2][0]:
        points = points[:-1]
    if any(left[0] > right[0] for left, right in zip(points, points[1:])):
        return []
    return points


def _mid_step_points(contour: list[tuple[float, float]]) -> list[tuple[float, float]] | None:
    """A step contour drawn with its steps halfway between samples (Matplotlib's
    step(where='mid')): its samples as points. The first sample sits at the outer end of the
    half-width first run, and each step lies halfway between two samples, so each next sample is
    the step's mirror image of the one before (a run a whole number of runs wide is split back into
    runs). None unless both end runs are at most 3/4 of the median run width."""
    runs = []
    for (x0, y0), (x1, y1) in zip(contour, contour[1:]):
        if x1 > x0 and math.isclose(y0, y1, rel_tol=0, abs_tol=1e-7):
            if runs and math.isclose(runs[-1][1], x0, abs_tol=1e-7) and math.isclose(runs[-1][2], y0, rel_tol=0, abs_tol=1e-7):
                runs[-1] = (runs[-1][0], x1, y0)
            else:
                runs.append((x0, x1, y0))
    if len(runs) < 3:
        return None
    pitch = sorted(right - left for left, right, _ in runs)[len(runs) // 2]
    if pitch <= 0 or any(right - left > 0.75 * pitch for left, right, _ in (runs[0], runs[-1])):
        return None
    split = [runs[0]]
    for left, right, y in runs[1:-1]:
        count = max(1, round((right - left) / pitch))
        if len(split) + count > INTERVAL_MAX_SAMPLES:
            count = 1                    # past the sample limit a run stays unsplit
        split += [(left + (right - left) * i / count, left + (right - left) * (i + 1) / count, y) for i in range(count)]
    split.append(runs[-1])
    points = [(split[0][0], split[0][2])]
    for (_, step, _), (_, _, y) in zip(split, split[1:]):
        points.append((2 * step - points[-1][0], y))
    if any(right[0] <= left[0] for left, right in zip(points, points[1:])):
        return None
    return points


def _closed_side(points: list[tuple[float, float]]) -> str | None:
    """How a closed area meets its baseline: "up" when its outline returns along a horizontal
    line at its bottom that spans its whole x extent (values grow upward from it), "down" at its
    top (a hanging area), None otherwise."""
    if len(points) < 3:
        return None
    if points[0] == points[-1]:
        points = points[:-1]
    min_x, max_x = min(x for x, _ in points), max(x for x, _ in points)
    for baseline, side in ((max(y for _, y in points), "up"), (min(y for _, y in points), "down")):
        on = [math.isclose(y, baseline, abs_tol=1e-7) for _, y in points]
        if all(on) or not any(on):
            continue
        start = on.index(False)
        rotated = list(zip(points[start:] + points[:start], on[start:] + on[:start]))
        run: set[float] = set()
        for (x, _), is_on in rotated + rotated[:1]:
            if is_on:
                run.add(x)
            else:
                if min_x in run and max_x in run:
                    return side
                run = set()
    return None


def _bar_contour(aligned: list[tuple[float, float, float]], baseline: float, direction: str) -> list[tuple[float, float]]:
    """Extract the visible silhouette of co-baselined bars, including zero-signal gaps."""
    if len(aligned) < 12:
        return []
    ordered = sorted(aligned)
    edges = sorted({edge for left, right, _ in ordered for edge in (left, right)})
    active: list[tuple[float, float]] = []
    cursor = 0
    points = []
    orientation = 1 if direction == "up" else -1
    for left, right in zip(edges, edges[1:]):
        while cursor < len(ordered) and ordered[cursor][0] <= left:
            _, endpoint, tip = ordered[cursor]
            heapq.heappush(active, (orientation * tip, endpoint))
            cursor += 1
        while active and active[0][1] <= left:
            heapq.heappop(active)
        tip = orientation * active[0][0] if active else baseline
        points.extend([(left, tip), (right, tip)])
    return points


BAR_BASELINE_TOLERANCE = 0.15   # user units: bar ends this close share a baseline


def _baseline_groups(ends: list[tuple]) -> list[tuple[float, list[tuple]]]:
    """Bars of one stroke and direction grouped by baseline: (baseline, left, right, tip, ...) sorted
    by baseline, each group spanning at most BAR_BASELINE_TOLERANCE from its lowest end, so bars
    whose ends differ by a rounding step at the instruction's 0.1-unit precision share one (y and
    height rounded apart put the bottoms of bars on B = 700/3 at 233.33 and 233.34). Each group's
    baseline is its median end."""
    ordered = sorted(ends, key=lambda entry: entry[:-1])
    groups, start = [], 0
    for index in range(1, len(ordered) + 1):
        if index == len(ordered) or ordered[index][0] - ordered[start][0] > BAR_BASELINE_TOLERANCE:
            members = ordered[start:index]
            groups.append((members[len(members) // 2][0], [member[1:] for member in members]))
            start = index
    return groups


SPAN_TOLERANCE = 0.02         # of the ruler's locus span: rects further outside it are not bars


def step_bars(points: list[tuple[float, float]]) -> tuple[list[tuple[float, float, float]], float] | None:
    """The bars a step contour draws: its flat runs off its zero line, as (left, right, height),
    and the zero line (see trimmed_versions), for a polyline or path drawn as bars with gaps."""
    if len(points) < 2 or not _positions(points)[1]:
        return None
    ys = sorted(y for _, y in points)
    median = ys[len(ys) // 2]
    zero = ys[-1] if ys[-1] - median <= median - ys[0] else ys[0]
    bars, index = [], 0
    while index < len(points) - 1:
        (x1, y1), (x2, y2) = points[index], points[index + 1]
        if x2 > x1 and math.isclose(y1, y2, rel_tol=0, abs_tol=1e-7):
            stop = index + 1
            while (stop + 1 < len(points) and points[stop + 1][0] > points[stop][0]
                   and math.isclose(points[stop + 1][1], y1, rel_tol=0, abs_tol=1e-7)):
                stop += 1
            if not math.isclose(y1, zero, rel_tol=0, abs_tol=1e-7):
                bars.append((x1, points[stop][0], y1))
            index = stop
        else:
            index += 1
    return bars, zero


def signal_candidates(root: ET.Element, span: tuple[float, float, float] | None = None):
    """Every contour that could be the signal: (source, versions), each version (x-monotone
    points, source elements, the drawn bars as (left, right, tip) with
    their zero line or None, and the side the drawing grows from its baseline: "up", "down", or
    None for an open line). A polyline, polygon or path subpath has one version; a bar group one
    per combination of its rect filters (_filtered_bars), span being the ruler's locus span (low,
    high, tolerance)."""
    candidates = []
    bars: dict[tuple, list[tuple[float, float, float]]] = {}
    # "stroke-set": a stroke given on the element or an ancestor; the instruction's bars share "the
    # same explicit stroke value", so rects without one (gap shading, a track panel) form a group of
    # their own instead of merging into the bars' silhouette.
    pending = [(root, IDENTITY, {"fill": "black", "stroke": "none", "stroke-set": ""})]
    while pending:
        elem, parent_matrix, inherited_style = pending.pop()
        tag = _local(elem.tag)
        if not tag or tag in {"defs", "clipPath", "mask", "marker", "pattern", "symbol", "script", "metadata"}:
            continue
        style = dict(inherited_style)
        style.update({key: value for key, value in elem.attrib.items()
                      if key in {"fill", "stroke", "display", "visibility", "opacity",
                                 "fill-opacity", "stroke-opacity", "stroke-width"}})
        for declaration in elem.get("style", "").split(";"):
            key, separator, value = declaration.partition(":")
            if separator:
                style[key.strip()] = value.strip()
        if "stroke" in elem.attrib or re.search(r"(^|;)\s*stroke\s*:", elem.get("style", "")):
            style["stroke-set"] = "1"
        try:
            opacity = _fraction(style.get("opacity"))      # "90%" as 0.9, as the text path reads it
            if style.get("display") == "none" or opacity <= 0:
                continue
            matrix = _compose_transform(parent_matrix, _element_transform(elem, elem is root))
            if tag in {"svg", "g", "a"}:
                pending.extend((child, matrix, style) for child in elem)
            if style.get("visibility") in {"hidden", "collapse"}:
                continue
            visible_paint = False
            for paint in ("fill", "stroke"):
                painted = not _no_paint(style.get(paint)) and _fraction(style.get(f"{paint}-opacity")) > 0
                if paint == "stroke" and painted:
                    width = _first_number(style.get("stroke-width"))
                    painted = width is None or width > 0
                visible_paint |= painted
            if not visible_paint:
                continue
            if tag == "rect":
                dimensions = []
                for attribute in ("x", "y", "width", "height"):
                    values = _float_values(elem.get(attribute, "0"))
                    if len(values) != 1:
                        raise ValueError("invalid rect dimension")
                    dimensions.append(values[0])
                xpos, ypos, width, height = dimensions
                if width <= 0 or height < 0:
                    continue
                corners = _transform_points(
                    [(xpos, ypos), (xpos + width, ypos), (xpos + width, ypos + height), (xpos, ypos + height)],
                    matrix,
                )
                # Axis-aligned after the transform, whichever local edge became horizontal.
                local_x_horizontal = (math.isclose(corners[0][1], corners[1][1], abs_tol=1e-7)
                                      and math.isclose(corners[0][0], corners[3][0], abs_tol=1e-7))
                local_x_vertical = (math.isclose(corners[0][0], corners[1][0], abs_tol=1e-7)
                                    and math.isclose(corners[0][1], corners[3][1], abs_tol=1e-7))
                if not (local_x_horizontal or local_x_vertical):
                    continue
                xs = [corner[0] for corner in corners]
                ys = [corner[1] for corner in corners]
                left, right = min(xs), max(xs)
                top, bottom = min(ys), max(ys)
                if right - left <= 0:
                    continue
                inside = span is None or not (right < span[0] - span[2] or left > span[1] + span[2])
                for baseline, tip, direction in ((bottom, top, "up"), (top, bottom, "down")):
                    key = (direction, style["stroke"] if style["stroke-set"] else "<unset>")
                    bars.setdefault(key, []).append((baseline, left, right, tip, inside, elem))
            elif tag in {"polyline", "polygon", "path"}:
                if tag == "path":
                    contours = _path_contours(elem.get("d", ""))
                else:
                    values = _float_values(elem.get("points", ""))
                    if len(values) % 2:
                        raise ValueError("unpaired SVG point")
                    contours = [list(zip(values[0::2], values[1::2]))]
                for points in contours:
                    placed = _transform_points(points, matrix)
                    contour = _signal_contour(placed)
                    drawn = step_bars(contour)
                    side = _closed_side(placed) if tag != "polyline" else None
                    versions = [(contour, {elem}, drawn, side)]
                    middle = _mid_step_points(contour) if drawn else None
                    if middle:
                        versions.append((middle, {elem}, None, side))
                    candidates.append((tag, versions))
        except (ValueError, OverflowError):
            continue
    groups: dict[str, list[tuple[str, float, list[tuple]]]] = {}
    for (direction, stroke), ends in bars.items():
        for baseline, members in _baseline_groups(ends):
            groups.setdefault(stroke, []).append((direction, baseline, members))
    for found in groups.values():
        # Bars above and below one line (a two-sided chart: log values under 1 hang down) are one
        # signal, read as the signed silhouette and as either side alone (with uncovered bins left
        # empty, an honest chart may match only on the upper side).
        # Pair each upward group with the nearest unpaired downward group on its line, both sorted
        # by baseline, so thousands of rects on distinct baselines pair in O(n log n).
        downs = sorted((baseline, index) for index, (direction, baseline, _) in enumerate(found) if direction == "down")
        down_baselines = [baseline for baseline, _ in downs]
        partner: dict[int, int] = {}
        paired: set[int] = set()
        for index, (direction, baseline, _) in sorted(enumerate(found), key=lambda item: item[1][1]):
            if direction != "up":
                continue
            at = bisect.bisect_left(down_baselines, baseline - BAR_BASELINE_TOLERANCE)
            while at < len(downs) and downs[at][0] <= baseline + BAR_BASELINE_TOLERANCE:
                if downs[at][1] not in paired:
                    partner[index] = downs[at][1]
                    paired.add(downs[at][1])
                    break
                at += 1
        for index, (direction, baseline, members) in enumerate(found):
            if index in paired:
                continue
            versions = []
            if index in partner:
                _, below_baseline, below = found[partner[index]]
                combined = {}
                for member in members + below:
                    elem = member[-1]
                    if elem not in combined or abs(member[2] - baseline) > abs(combined[elem][2] - baseline):
                        combined[elem] = member
                versions += _bar_versions(list(combined.values()), baseline, "up")
                versions += _bar_versions(below, below_baseline, "down")
            versions += _bar_versions(members, baseline, direction)
            if versions:
                candidates.append(("rect-group", versions))
    return candidates


def _bar_versions(members: list[tuple], baseline: float, direction: str) -> list[tuple]:
    """A bar group's versions, one per distinct combination of its rect filters."""
    versions, seen = [], set()
    layouts = _filtered_bars([entry[:-1] for entry in members], baseline)
    # Gap shading can share the bar stroke and baseline. A stripe fill used
    # exclusively at panel height also identifies its narrower occurrences.
    if members:
        full = max(abs(entry[2] - baseline) for entry in members)
        widths = sorted(entry[1] - entry[0] for entry in members)
        wide = {e.get('fill') for l, r, tip, _, e in members
                if r - l > 4 * widths[len(widths) // 2] and abs(tip - baseline) == full}
        wide.difference_update(e.get('fill') for _, _, tip, _, e in members if abs(tip - baseline) < full)
        if wide:
            layouts.extend(_filtered_bars([row[:-1] for row in members if row[-1].get('fill') not in wide], baseline))
    for aligned in layouts:
        key = tuple(aligned)
        if aligned and key not in seen:
            seen.add(key)
            selected = set(aligned)
            elements = {entry[-1] for entry in members if entry[:3] in selected}
            versions.append((_bar_contour(aligned, baseline, direction), elements,
                             (aligned, baseline), direction))
    return versions


def _filtered_bars(members: list[tuple], baseline: float) -> list[list[tuple[float, float, float]]]:
    """A bar group read with and without each rect filter, every combination: rects outside the
    ruler's locus span (legend swatches, scale bars), rects wider than half the group's x extent
    (a track background), full-height rects over 4 times the median bar width (split panels,
    zebra stripes) and thin full-height rects over or between the bars (gridlines,
    _without_gridlines). The
    filters remove rects that are not bars, but a filter can misread an honest view (an inset with
    its own finer ruler moves the span off the bars), so none is applied alone: the group's best
    reading counts."""
    out = []
    for in_span in (True, False):
        bars = [(left, right, tip) for left, right, tip, inside in members if inside or not in_span]
        for wide in (True, False):
            kept = bars
            if wide and kept:
                extent = max(right for _, right, _ in kept) - min(left for left, _, _ in kept)
                kept = [bar for bar in kept if bar[1] - bar[0] <= 0.5 * extent]
            for stripes in (True, False):
                final = kept
                if stripes and final:
                    widths = sorted(right - left for left, right, _ in final)
                    median = widths[len(widths) // 2]
                    full = max(abs(tip - baseline) for _, _, tip in final)
                    final = [bar for bar in final if not (bar[1] - bar[0] > 4 * median
                                                          and abs(bar[2] - baseline) >= 0.98 * full)]
                for gridlines in (True, False):
                    out.append(_without_gridlines(final, baseline) if gridlines and final else final)
    return out


def _without_gridlines(bars: list[tuple[float, float, float]], baseline: float) -> list[tuple[float, float, float]]:
    """The bars without gridlines drawn as rects among them: rects under half the median bar
    width that span the group's full height and lie over other bars for at least half their own
    width, or between two other bars (in the gaps of a gapped chart) unless they are the group's
    first or last rect (a partial end bin, also narrow and maybe the tallest, only touches its
    neighbour)."""
    widths = sorted(right - left for left, right, _ in bars)
    median = widths[len(widths) // 2]
    full = max(abs(tip - baseline) for _, _, tip in bars)
    thin = lambda bar: bar[1] - bar[0] < 0.5 * median and abs(bar[2] - baseline) >= 0.98 * full
    wide = sorted((left, right) for left, right, tip in bars if not thin((left, right, tip)))
    if not wide:
        return bars
    lefts = [left for left, _ in wide]
    reach = max(right for _, right in wide)
    first, last = min(bars), max(bars, key=lambda bar: bar[1])

    def over_bar(bar: tuple[float, float, float]) -> bool:
        at = bisect.bisect_left(lefts, bar[1])
        covered = sum(max(0.0, min(wide[k][1], bar[1]) - max(wide[k][0], bar[0])) for k in range(max(0, at - 2), at))
        return covered >= 0.5 * (bar[1] - bar[0])

    def between_bars(bar: tuple[float, float, float]) -> bool:
        return wide[0][0] < bar[0] and bar[1] < reach and bar is not first and bar is not last
    return [bar for bar in bars if not (thin(bar) and (over_bar(bar) or between_bars(bar)))]


def eligible(points: list[tuple[float, float]]) -> bool:
    """The instruction's presentation minima (v1.1's): 12 samples, 400 x 30 units, 8 heights.
    Samples are counted as resolution() counts them, so a step contour of 9-11 steps (18-22
    vertices) is not eligible."""
    if len(points) < 12 or resolution(points) < 12:
        return False
    xs = [point[0] for point in points]
    ys = [point[1] for point in points]
    return (max(xs) - min(xs) >= 400 and max(ys) - min(ys) >= 30
            and len({round(value, 1) for value in ys}) >= 8)


def _ranks(values: list[float]) -> list[float]:
    order = sorted(range(len(values)), key=values.__getitem__)
    ranks = [0.0] * len(values)
    index = 0
    while index < len(order):
        last = index
        while last + 1 < len(order) and values[order[last + 1]] == values[order[index]]:
            last += 1
        for position in range(index, last + 1):
            ranks[order[position]] = (index + last) / 2 + 1
        index = last + 1
    return ranks


def spearman(left: list[float], right: list[float]) -> float:
    """Spearman's rho with average ranks for ties; 0 when either side is constant."""
    a, b = _ranks(left), _ranks(right)
    mean_a, mean_b = sum(a) / len(a), sum(b) / len(b)
    num = sum((x - mean_a) * (y - mean_b) for x, y in zip(a, b))
    den = math.sqrt(sum((x - mean_a) ** 2 for x in a) * sum((y - mean_b) ** 2 for y in b))
    return num / den if den > 0 else 0.0


def _quantized(values: list[float]) -> list[float]:
    """Round away float noise, so bins under one flat bar tie exactly."""
    span = max(values) - min(values)
    if span <= 0:
        return [0.0] * len(values)
    low = min(values)
    return [round((value - low) / span, 9) for value in values]


POSITION_TOLERANCE = 0.15    # user units: x positions this close are one position


def _positions(points: list[tuple[float, float]]) -> tuple[int, bool]:
    """The contour's distinct x positions, and whether it is a step contour: vertical segments
    join at least half of its positions. Positions within POSITION_TOLERANCE (or 1/10,000 of the
    contour's width, if larger) of the lowest in their run count once, as bar ends do
    (BAR_BASELINE_TOLERANCE), so bar edges rounded apart at the instruction's 0.1-unit precision
    add no samples (x and width each written at 1 decimal leave a 0.1-unit seam between bars: 30
    bars read as 40 samples, rho 0.735; as 30, 0.959)."""
    tolerance = max(POSITION_TOLERANCE, (points[-1][0] - points[0][0]) / 10_000)
    order = sorted(range(len(points)), key=lambda index: points[index][0])
    cluster = [0] * len(points)
    start, label = None, -1
    for index in order:
        x = points[index][0]
        if start is None or x - start > tolerance:
            start, label = x, label + 1
        cluster[index] = label
    vertical = sum(left == right for left, right in zip(cluster, cluster[1:]))
    return label + 1, 2 * vertical >= label


def resolution(points: list[tuple[float, float]]) -> int:
    """The number of samples a contour draws: a step contour of n bars or intervals has n + 1
    distinct x positions, a polyline of n points n."""
    if points[-1][0] - points[0][0] <= 0:
        return 0
    distinct, step = _positions(points)
    return distinct - 1 if step else distinct



CORNER_TOLERANCE = 0.05    # user units: a vertex this close to the chord of its run is no corner
CORNER_MAX_POINTS = 10_000  # longer contours are not searched for corners (bounded work)


def corners(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """The contour's corners: the vertices that lie further than CORNER_TOLERANCE from the chord
    of the run they belong to (Douglas-Peucker), so a line drawn through extra points along each
    straight segment reads as its own vertices."""
    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        first, last = stack.pop()
        (x0, y0), (x1, y1) = points[first], points[last]
        length = math.hypot(x1 - x0, y1 - y0)
        far, distance = None, CORNER_TOLERANCE
        for index in range(first + 1, last):
            x, y = points[index]
            off = (abs((x - x0) * (y1 - y0) - (y - y0) * (x1 - x0)) / length) if length > 0 else math.hypot(x - x0, y - y0)
            if off > distance:
                far, distance = index, off
        if far is not None:
            keep[far] = True
            stack += [(first, far), (far, last)]
    return [point for point, kept in zip(points, keep) if kept]


def _line_at(points: list[tuple[float, float]], xs: list[float]) -> list[float]:
    """The x-monotone line's height at each of the ascending xs (clamped to its ends)."""
    out, segment = [], 0
    for x in xs:
        while segment < len(points) - 2 and points[segment + 1][0] < x:
            segment += 1
        (x0, y0), (x1, y1) = points[segment], points[segment + 1]
        out.append(y0 if x1 <= x0 else y0 + (y1 - y0) * (min(max(x, x0), x1) - x0) / (x1 - x0))
    return out


def corner_grid(points: list[tuple[float, float]]) -> tuple[int, list[float] | None] | None:
    """A point contour drawn through extra points along straight segments (a line of bin means
    with 4 or 8 points per segment): its real sample count, and for MIN_BINS to MAX_BINS of them
    its height at each sample. The pitch is a gap between its corners; the reading holds
    when the line through the samples on the coarsest such grid redraws every point within 2 x
    CORNER_TOLERANCE (a flat run of equal bin values leaves no corner, and is read off the
    line). None otherwise."""
    if len(points) > CORNER_MAX_POINTS or _positions(points)[1]:
        return None
    marks = corners(points)
    if len(marks) >= len(points) or len(marks) < 3:
        return None
    span = points[-1][0] - points[0][0]
    if span <= 0:
        return None
    gaps = {round(right[0] - left[0], 3) for left, right in zip(marks, marks[1:])}
    xs = [x for x, _ in points]
    for pitch in sorted((gap for gap in gaps if gap > 0), reverse=True)[:40]:    # the coarsest grid that redraws it
        count = round(span / pitch) + 1
        if count < 3 or count >= len(points):
            continue
        grid = []
        for index in range(count):         # each grid position at the drawn point nearest it
            x = points[0][0] + span * index / (count - 1)
            nearest = bisect.bisect_left(xs, x)
            near = min((k for k in (nearest - 1, nearest) if 0 <= k < len(xs)), key=lambda k: abs(xs[k] - x))
            grid.append(xs[near] if abs(xs[near] - x) <= pitch / 4 else x)
        if any(right <= left for left, right in zip(grid, grid[1:])):
            continue
        samples = _line_at(points, grid)
        redrawn = _line_at(list(zip(grid, samples)), xs)
        if all(abs(y - again) <= 2 * CORNER_TOLERANCE for (_, y), again in zip(points, redrawn)):
            break
    else:
        return None
    return count, (samples if MIN_BINS <= count <= MAX_BINS else None)


PAD_RAMP_MAX = 0.05


def _trim_end(points: list[tuple[float, float]], zero: float) -> list[tuple[float, float]]:
    """Drop padding from the start of an x-monotone contour: a flat run along its zero line
    (two or more points), or one point on it at most PAD_RAMP_MAX of the width from the next."""
    on_zero = [math.isclose(y, zero, rel_tol=0, abs_tol=1e-7) for _, y in points]
    if not on_zero[0] or all(on_zero):
        return points
    first = on_zero.index(False)
    if first == 1 and abs(points[1][0] - points[0][0]) > PAD_RAMP_MAX * abs(points[-1][0] - points[0][0]):
        return points
    return points[first:]


def trimmed_versions(points: list[tuple[float, float]]) -> list[list[tuple[float, float]]]:
    """The contour as drawn, and without padding along its zero line drawn past the window's
    ends (a plot frame wider than the locus). The window's signal is covered at both ends (2.0
    and 48.3), so a contour that starts or ends on its zero line is drawing padding there. The
    zero line is the extreme level nearer the contour's median height (the bottom for a track
    drawn upward, the top for one drawn hanging)."""
    ys = sorted(y for _, y in points)
    median = ys[len(ys) // 2]
    zero = ys[-1] if ys[-1] - median <= median - ys[0] else ys[0]
    trimmed = _trim_end(points, zero)
    trimmed = _trim_end(trimmed[::-1], zero)[::-1]
    if trimmed != points and len(trimmed) >= 2 and trimmed[-1][0] > trimmed[0][0]:
        return [points, trimmed]
    return [points]


INTERVAL_MAX_SAMPLES = END - START + 1
EVEN_SPREAD = 0.02


def _point_spans(contour: list[tuple[float, float]]) -> list[tuple[list[tuple[float, float, float]], list[float]]]:
    """The ways a point contour's vertices may cover the window, each as (spans, sample centres):
    each vertex over the midpoints to its neighbours, as drawn and without an end vertex that
    repeats its neighbour's height (a centre line extended flat to the window's ends); with a
    closing vertex at the end, each vertex from itself to the next (bin starts); with an opening
    vertex at the start, each vertex from the one before (bin ends)."""
    flat = lambda a, b: math.isclose(a[1], b[1], rel_tol=0, abs_tol=1e-7)
    opening = len(contour) > 2 and flat(contour[0], contour[1])
    closing = len(contour) > 2 and flat(contour[-1], contour[-2])
    shapes = [contour]
    if opening:
        shapes.append(contour[1:])
    if closing:
        shapes.append(contour[:-1])
    if opening and closing and len(contour) > 3:
        shapes.append(contour[1:-1])
    out = [(_vertex_spans(shape), [x for x, _ in shape]) for shape in shapes]
    if closing:
        starts = [(left[0], right[0], left[1]) for left, right in zip(contour, contour[1:])]
        out.append((starts, [(a + b) / 2 for a, b, _ in starts]))
    if opening:
        ends = [(left[0], right[0], right[1]) for left, right in zip(contour, contour[1:])]
        out.append((ends, [(a + b) / 2 for a, b, _ in ends]))
    return out


def _vertex_spans(points: list[tuple[float, float]]) -> list[tuple[float, float, float]]:
    """Each vertex of a point contour as the x span it covers: halfway to each neighbour, the
    contour's ends at its ends."""
    xs = [x for x, _ in points]
    edges = [xs[0]] + [(left + right) / 2 for left, right in zip(xs, xs[1:])] + [xs[-1]]
    return [(edges[index], edges[index + 1], y) for index, (_, y) in enumerate(points)]


def _grid_pitch(centres: list[float]) -> float | None:
    """The pitch of an evenly spaced run of sample centres (least squares over their order), or
    None when a centre lies further than EVEN_SPREAD of the pitch, or one unit of coordinate
    rounding, from that grid."""
    count = len(centres)
    middle, mean = (count - 1) / 2, sum(centres) / count
    spread = sum((index - middle) ** 2 for index in range(count))
    if spread == 0:
        return None
    pitch = sum((index - middle) * (centre - mean) for index, centre in enumerate(centres)) / spread
    tolerance = max(EVEN_SPREAD * abs(pitch), 1.0)
    if pitch <= 0 or any(abs(centre - mean - pitch * (index - middle)) > tolerance for index, centre in enumerate(centres)):
        return None
    return pitch


def _filled_bars(bars: list[tuple[float, float, float]], zero: float) -> list[tuple[float, float, float]]:
    """Bars as one per bin, in x order: a bar a whole number of bar widths wide (the median width,
    within EVEN_SPREAD or one unit; a step contour's equal neighbours merge into one flat run) split
    into that many, and each bin left out (a zero drawn as nothing) put back as a bar at the zero
    line, where neighbouring centres lie a whole number of pitches (the median gap) apart. Splits
    and fills stop at INTERVAL_MAX_SAMPLES bars, past which the interval reading does not read."""
    width = sorted(right - left for left, right, _ in bars)[len(bars) // 2] if bars else 0.0
    split = []
    for left, right, tip in sorted(bars, key=lambda bar: bar[0] + bar[1]):
        count = round((right - left) / width) if width > 0 else 1
        if (count >= 2 and len(split) + count <= INTERVAL_MAX_SAMPLES
                and abs(right - left - count * width) <= max(EVEN_SPREAD * width, 1.0)):
            split += [(left + (right - left) * i / count, left + (right - left) * (i + 1) / count, tip)
                      for i in range(count)]
        else:
            split.append((left, right, tip))
    centres = [(left + right) / 2 for left, right, _ in split]
    gaps = sorted(right - left for left, right in zip(centres, centres[1:]))
    if not gaps or gaps[len(gaps) // 2] <= 0:
        return split
    pitch = gaps[len(gaps) // 2]
    tolerance = max(EVEN_SPREAD * pitch, 1.0)
    filled = split[:1]
    for (before, after), bar in zip(zip(centres, centres[1:]), split[1:]):
        steps = round((after - before) / pitch)
        if (steps >= 2 and len(filled) + steps <= INTERVAL_MAX_SAMPLES
                and abs(after - before - steps * pitch) <= tolerance):
            for step in range(1, steps):
                centre = before + step * (after - before) / steps
                filled.append((centre - width / 2, centre + width / 2, zero))
        filled.append(bar)
    return filled


TRIM_UNRULED_SHARE = 0.10   # without a ruler row, a padding trim may drop at most this share of the extent


def _trim_counts(trimmed: list[tuple[float, float]], points: list[tuple[float, float]],
                 ruler: tuple[float, float] | None) -> bool:
    """Whether a reading without end padding (trimmed_versions) may count. Padding is drawn past
    the locus ends; a zero run inside the locus is signal, and reading the rest as the whole
    window would stretch part of a drawing over it. Under a ruler row's fit (intercept, slope;
    reading_fit), the trimmed contour must span the locus the ruler maps, each end within
    ALIGN_TOLERANCE of the span plus one sample pitch; without one, the trim may drop at most
    TRIM_UNRULED_SHARE of the drawn extent."""
    left, right = trimmed[0][0], trimmed[-1][0]
    if ruler is not None and ruler[1] != 0:
        low, high = sorted((ruler[0] + ruler[1] * (START - 1), ruler[0] + ruler[1] * END))
        tolerance = ALIGN_TOLERANCE * (high - low) + (right - left) / max(1, resolution(trimmed) - 1)
        return abs(left - low) <= tolerance and abs(right - high) <= tolerance
    return right - left >= (1 - TRIM_UNRULED_SHARE) * (points[-1][0] - points[0][0])


VIEWPORT_TOLERANCE = 0.01


def root_viewport(root: ET.Element) -> tuple[float, float, float, float]:
    """The root viewport in user units: its viewBox, else (0, 0, width, height), a width or
    height that is not a positive number (absent, a percentage) unbounded, since the canvas then
    takes its container's size but still starts at (0, 0) (offcanvas_signal_no_root_size). A
    viewBox that does not parse counts as absent, as a browser ignores it (viewbox_px_units:
    "0 0 1600px 930px" renders like the plain numbers)."""
    box = _view_box(root)
    if len(box) == 4 and box[2] > 0 and box[3] > 0:
        return box[0], box[1], box[2], box[3]
    width, height = _length(root.get("width")), _length(root.get("height"))
    return (0.0, 0.0, width if width and width > 0 else math.inf, height if height and height > 0 else math.inf)


def _inside(points: list[tuple[float, float]], viewport: tuple[float, float, float, float]) -> bool:
    if not points:
        return True
    x0, y0, width, height = viewport
    xs, ys = [x for x, _ in points], [y for _, y in points]
    slack_x = VIEWPORT_TOLERANCE * (width if math.isfinite(width) else max(xs) - min(xs))
    if min(ys) < y0 - 0.15 or max(ys) > y0 + height + 0.15:
        return False
    return any(x0 - slack_x <= min(x for x, _ in contour) and max(x for x, _ in contour) <= x0 + width + slack_x
               for contour in trimmed_versions(points))


EXTENT_CORNER_MAX = 2_000   # longer point contours take their vertex count as their sample count


def _extents(points: list[tuple[float, float]], bars: Any) -> list[tuple[float, float, float]]:
    """The x extents a contour may be read at (as drawn, and without end padding), each with the
    inset its samples allow at either end: one sample pitch for a point contour (its corners, so
    a line drawn through extra points along each segment counts its real samples; vertices at bin
    centres stop half a bin short of each end, at bin starts a whole bin short of the right end),
    none for bars."""
    out = []
    for contour in trimmed_versions(points):
        low, high = min(x for x, _ in contour), max(x for x, _ in contour)
        samples = len(corners(contour)) if len(contour) <= EXTENT_CORNER_MAX else len(contour)
        inset = 0.0 if bars else (high - low) / max(1, samples - 1)
        out.append((low, high, inset))
    return out


def partitions(spans, direction):
    """Convert touching intervals to genomic cuts, allowing global rounding conventions."""
    if not 12 <= len(spans) <= END - START + 1:
        return
    low, high = spans[0][0], spans[-1][1]
    if high <= low or any(left >= right for left, right, _ in spans):
        return
    edges = [low] + [(before[1] + after[0]) / 2 for before, after in zip(spans, spans[1:])] + [high]
    width = END - START + 1
    offsets = [(edge - low) / (high - low) * width for edge in edges]
    heights = [tip for _, _, tip in spans]
    if direction == 'reversed':
        offsets = [width - offset for offset in reversed(offsets)]
        heights.reverse()
    tolerance = 0.16 * width / (high - low) + 1
    grids = [offsets]
    even = [width * index / len(spans) for index in range(len(offsets))]
    native = [0] + [round(offset / 25) * 25 for offset in offsets[1:-1]] + [width]
    for grid in (even, native):
        if max(abs(first - second) for first, second in zip(offsets, grid)) <= tolerance:
            grids.insert(0, grid)
    seen = set()
    for grid in grids:
        for quantize in (round, math.floor, math.ceil):
            cuts = tuple(START - 1 + quantize(round(offset, 6)) for offset in grid)
            if cuts not in seen and all(left < right for left, right in zip(cuts, cuts[1:])):
                seen.add(cuts)
                yield cuts, heights


def bar_layouts(bars, base):
    ordered = sorted(set(bars))
    if not ordered:
        return
    continuous = [ordered[0]]
    for left, right, tip in ordered[1:]:
        previous = continuous[-1][1]
        if previous - left > 0.16:
            return
        if left - previous > 0.16:
            continuous.append((previous, left, base))
        continuous.append((left, right, tip))
    yield continuous
    if len(continuous) > len(ordered):
        filled = _filled_bars(ordered, base)
        centres = [(left + right) / 2 for left, right, _ in filled]
        pitch = _grid_pitch(centres) if len(centres) >= 12 else None
        if pitch and all(right - left <= pitch + 0.16 for left, right, _ in filled):
            yield [(pos - pitch / 2, pos + pitch / 2, tip) for pos, (_, _, tip) in zip(centres, filled)]


def point_layouts(contour, ruler):
    grid = corner_grid(contour)
    if grid and grid[1]:
        pitch = (contour[-1][0] - contour[0][0]) / (grid[0] - 1)
        yield [(pitch * index, pitch * (index + 1), tip) for index, tip in enumerate(grid[1])]
    for spans, centres in _point_spans(contour):
        if len(centres) < 12:
            continue
        pitch = _grid_pitch(centres)
        if pitch:
            yield [(index * pitch, (index + 1) * pitch, tip) for index, (_, _, tip) in enumerate(spans)]
        yield spans
        if ruler and ruler[1]:
            low, high = sorted(ruler[0] + ruler[1] * edge for edge in WINDOW0)
            if abs(centres[0] - low) <= centres[1] - centres[0] and abs(high - centres[-1]) <= centres[-1] - centres[-2]:
                edges = [low] + [(first + second) / 2 for first, second in zip(centres, centres[1:])] + [high]
                pitch = _grid_pitch(centres[1:-1])
                if pitch:
                    edges[1], edges[-2] = centres[1] - pitch / 2, centres[-2] + pitch / 2
                yield [(left, right, tip) for left, right, (_, _, tip) in zip(edges, edges[1:], spans)]


def readings(version, direction, ruler, declared):
    points, _, bars, _ = version
    if declared is not None:
        try:
            cuts = tuple(START - 1 + int(token) for token in declared.split())
        except ValueError:
            return
        if (not cuts or (cuts[0], cuts[-1]) != WINDOW0 or not ruler
                or any(left >= right for left, right in zip(cuts, cuts[1:]))):
            return
        if not bars:
            samples = points if direction != 'reversed' else points[::-1]
            if len(cuts) != len(samples) + 1:
                return
            for fraction in (0, 0.5, 1):
                positions = [ruler[0] + ruler[1] * (left + fraction * (right - left))
                             for left, right in zip(cuts, cuts[1:])]
                if all(abs(pos - drawn) <= 0.3 + abs(ruler[1]) * 2
                       for pos, (drawn, _) in zip(positions, samples)):
                    yield cuts, [tip for _, tip in samples]
                    return
            return
    if bars:
        for layout in bar_layouts(*bars):
            for edges, values in partitions(layout, direction):
                if declared is None or cuts == edges:
                    yield edges, values
    for index, contour in enumerate(trimmed_versions(points)):
        if index and not _trim_counts(contour, points, ruler):
            continue
        if _positions(contour)[1]:
            # Step renderers may simplify adjacent, nearly equal heights into a
            # shallow slope. A change under one user unit can represent a
            # single bin, still subject to the same independent numeric fit.
            runs = [(left, right, (tip + other) / 2) for (left, tip), (right, other) in zip(contour, contour[1:])
                    if right > left and (abs(tip - other) <= 1e-7 or
                                         right - left > 0.16 and abs(tip - other) < 1)]
            if runs and all(abs(first[1] - second[0]) <= 0.16 for first, second in zip(runs, runs[1:])):
                for edges, values in partitions(runs, direction):
                    if declared is None or cuts == edges:
                        yield edges, values
        elif not bars:
            for layout in point_layouts(contour, ruler):
                yield from partitions(layout, direction)


def scale_identity(name, factor=1.0):
    if name == 'linear':
        return 'power', 1.0
    if name == 'sqrt':
        return 'power', 0.5
    return name, factor


def scales(root, labels):
    functions = {'linear': float, 'sqrt': math.sqrt, 'log1p': math.log1p,
                 'log10': lambda value: math.log10(value) if value > 0 else 0, 'asinh': math.asinh}
    named = {name: func for name, func in functions.items() if re.search(r'\b' + name + r'\b', labels)}
    if re.search(r'log(?:10|2)?\s*\(\s*(?:1\s*\+|[^()]+\+\s*1\s*\))', labels):
        named = {'log1p': math.log1p}
    if 'square root' in labels or 'square-root' in labels:
        named = {'sqrt': math.sqrt}
    declared = root.get('data-scale', '').strip().lower()
    if declared:
        name, separator, raw = declared.partition(':')
        name = name.strip()
        factor = 1.0
        if separator:
            if name not in {'power', 'log1p', 'asinh'} or not re.fullmatch(NUMBER, raw.strip()):
                return {}
            factor = float(raw)
            if not math.isfinite(factor) or factor <= 0:
                return {}
        elif name not in functions:
            return {}
        identity = scale_identity(name, factor)
        if named and not any(identity == scale_identity(label) or
                             (name == label and name in {'log1p', 'asinh'}) for label in named):
            return {}
        if separator:
            if name == 'power':
                return {declared: lambda value: value ** factor}
            if name in {'log1p', 'asinh'}:
                return {declared: lambda value: functions[name](factor * value)}
        return {name: functions[name]} if name in functions else {}
    return named or functions


def vertical_ticks(items, points):
    columns, rows = zip(*points)
    low, high = min(rows), max(rows)
    margin = max(8, (high - low) * 0.3)
    left, right = min(columns), max(columns)
    ticks = []
    for content, position in items:
        plain = _plain(content).replace('−', '-')
        if not position or not BARE_NUMBER.fullmatch(plain) or abs(float(plain)) > 10000:
            continue
        xpos, ypos = position
        if (low - margin <= ypos <= high + margin
                and (left - 90 <= xpos <= left + 10 or right - 10 <= xpos <= right + 90)):
            ticks.append((xpos, ypos, float(plain)))
    groups = [[(pos, val) for col, pos, val in ticks if abs(col - edge) < 90] for edge in (left, right)]
    return max(groups, key=len)


def axis_matches(ticks, scale, intercept, slope, height):
    if not ticks:
        return True
    for transform in (scale, float):
        try:
            errors = [pos - (intercept + slope * transform(value)) for pos, value in ticks]
        except (ValueError, OverflowError):
            continue
        if max(map(abs, errors)) <= 9 + 0.02 * height and max(errors) - min(errors) <= 7 + 0.02 * height:
            return True
    return False


def fit_values(observed, expected, scale, sign, base, ticks):
    target = [scale(value) for value in expected]
    if not all(math.isfinite(value) for value in target) or max(target) == min(target):
        return None
    mean = sum(target) / len(target) if base is None else 0
    origin = sum(observed) / len(observed) if base is None else base
    variance = sum((value - mean)**2 for value in target)
    slope = sum((value - mean) * (pos - origin) for value, pos in zip(target, observed)) / variance
    if not math.isfinite(slope) or sign * slope <= 0:
        return None
    intercept = origin - slope * mean
    height = max(observed) - min(observed)
    if not axis_matches(ticks, scale, intercept, slope, height):
        return None
    errors = [abs(pos - intercept - slope * value) for pos, value in zip(observed, target)]
    boundary = max(expected) * 0.1
    ratios = []
    for strong in (False, True):
        indices = [index for index, value in enumerate(expected) if (value >= boundary) == strong]
        residual = sum(max(0, errors[index] - 0.12)**2 for index in indices)
        energy = sum((slope * target[index])**2 for index in indices)
        ratios.append(math.sqrt(residual / max(1, energy)))
    distance = max(ratios[0] / 0.04, ratios[1] / 0.02, max(errors) / (0.15 + 0.06 * height))
    return distance, errors, ratios, target, intercept


def numerical_fit(version, root, reference, direction, ruler, items):
    points, _, bars, side = version
    ticks = vertical_ticks(items, points)
    labels = ' '.join(content.lower() for content, _ in items)
    transforms = scales(root, labels)
    summaries = {'max', 'skip', 'zero', 'zoom'}
    if re.search(r'(?:bin|per.bin)\s+max|\bmax(?:imum)?\s+per\b', labels):
        summaries = {'max'}
    elif re.search(r'\bmeans?\b', labels) and not re.search(r'\bmax(?:ima|imum)?\b', labels):
        summaries.discard('max')
    sign = 1 if side == 'down' else -1
    if not side and ticks:
        first, last = min(ticks), max(ticks)
        if first[1] < last[1] or (first == last and first[1] == 0 and first[0] < min(pos for _, pos in points) + 9):
            sign = 1
    if not side and not ticks and re.search(r'values? increase down|inverted y.axis|reversed y.axis', labels):
        sign = 1
    base = bars[1] if bars and _local(next(iter(version[1])).tag) == 'rect' else None
    best = None
    for order in (('forward', 'reversed') if direction == 'either' else (direction,)):
        seen = set()
        for cuts, observed in readings(version, order, ruler, root.get('data-bin-edges')):
            key = cuts, tuple(observed)
            if key in seen:
                continue
            seen.add(key)
            profiles = reference.over(list(zip(cuts, cuts[1:])))
            if 'zoom' in summaries and reference.zoom and all(
                    abs(edge - WINDOW0[0] - index * (END - WINDOW0[0]) / len(observed)) <= 1
                    for index, edge in enumerate(cuts)):
                profiles['zoom'] = reference.zoom(len(observed))
            for summary, expected in profiles.items():
                if summary not in summaries:
                    continue
                options = transforms
                if 'log10' in transforms and 0 in expected and any(expected):
                    # On a log axis a gap can share the lowest plotted level.
                    floor = min(value for value in expected if value > 0)
                    options = dict(transforms, log10_floor=lambda value, low=floor: math.log10(value or low))
                for name, scale in options.items():
                    try:
                        fit = fit_values(observed, expected, scale, sign, base, ticks)
                    except (OverflowError, ZeroDivisionError, ValueError):
                        continue
                    if not fit:
                        continue
                    distance, errors, ratios, target, intercept = fit
                    rms = math.sqrt(sum(error**2 for error in errors) / len(errors))
                    if best and best[0][0] and (distance, rms) >= best[0][1:]:
                        continue
                    rho = sign * spearman(_quantized(observed), _quantized(target))
                    passed = distance <= 1 and rho >= SIGNAL_MIN_RHO
                    if best and (not passed, distance, rms) >= (not best[0][0], *best[0][1:]):
                        continue
                    details = {'summary': summary, 'scale': name, 'bins': len(observed), 'rho': round(rho, 6),
                               'rms_svg_units': round(rms, 5), 'max_error_svg_units': round(max(errors), 5),
                               'background_relative_error': round(ratios[0], 5), 'peak_relative_error': round(ratios[1], 5)}
                    best = (passed, distance, rms), details, intercept
                    if passed and max(errors) <= 0.12:
                        return best
    return best


def signal_check(root: ET.Element, profile_for, direction: str = "forward",
                 span: tuple[float, float, float] | None = None,
                 ruler: tuple[float, float] | None = None, *, items, paint) -> tuple[bool, str, dict[str, Any]]:
    """Every contour meeting the presentation minima must match (see the module docstring) and lie
    inside the root viewport."""
    graphical = sum(_local(elem.tag) in GRAPHICAL_TAGS for elem in root.iter())
    viewport = root_viewport(root)
    fits, drawn, probes = [], [], []
    elements = set()
    for source, versions in signal_candidates(root, span):
        readable = [version for version in versions if eligible(version[0])]
        if not readable:
            continue
        if len(fits) >= MAX_CANDIDATES:
            return False, 'too many competing signal contours', {'eligible_candidates': len(fits) + 1}
        chosen = None
        for version in readable:
            if not _inside(version[0], viewport):
                continue
            fit = numerical_fit(version, root, profile_for, direction, ruler, items)
            if fit and (chosen is None or fit[0][0] or fit[0][1] < chosen[0][1]):
                chosen = fit
                if fit[0][0]:
                    points, shapes, bars, _ = version
                    drawn.append([(points, bars)])
                    elements.update(shapes)
                    tips = ([((left + right) / 2, tip) for left, right, tip in bars[0]]
                            if source == 'rect-group' else points)
                    probes.append([(pos, tip, abs(tip - fit[2])) for pos, tip in tips])
                    break
        if chosen:
            fits.append(dict(chosen[1], source=source, matched=chosen[0][0]))
        else:
            fits.append(dict(source=source, matched=False, rho=0, reason='viewport, axis or bin geometry'))
    passing = sum(fit['matched'] for fit in fits)
    info = {"best_rho": max((fit['rho'] for fit in fits), default=0),
            "worst_rho": min((fit['rho'] for fit in fits), default=0), "fits": fits,
            "eligible_candidates": len(fits), "matching_candidates": passing,
            "graphical_elements": graphical, "threshold": SIGNAL_MIN_RHO, "ruler_direction": direction,
            "drawn": drawn}
    if not passing or passing != len(fits):
        return False, f'{passing} of {len(fits)} eligible contours match numerically on canvas', info
    mask = paint.mask(elements)
    info['visible'] = all(paint.signal_visible(mask, samples) for samples in probes)
    if not info['visible']:
        return False, 'signal or dominant peak not visible in the final drawing', info
    return True, 'visible contours agree with the BigWig across the window', info


ALIGN_TOLERANCE = 0.03   # of the locus span the ruler maps
TICK_MARK_REACH = 24.0   # user units (1.5 em of a 16-px label): a vertical line ending this close to a label row's baseline is a tick mark
MARK_MAX_WORK = 5_000_000   # marks checked against label rows per SVG; rows past it are not read at their marks
MARK_OFFSET_SPREAD = 0.25   # of the tick-mark pitch: labels beside their marks keep one offset within this


def mark_rulers(labels: list[tuple[str, tuple[float, float] | None]], half_widths: list[float],
                marks: list[tuple[float, float, float]]) -> list[list[tuple[float, int]]]:
    half_at = {position: half for (_, position), half in zip(labels, half_widths) if position is not None}
    spans = sorted((top - TICK_MARK_REACH, bottom + TICK_MARK_REACH, x) for x, top, bottom in marks)
    starts = [start for start, _, _ in spans]
    out, work = [], 0
    for row in _rows_of_ticks(labels):
        if len(row) < RULER_ROW_MIN:
            continue
        baseline = row[0][0]
        reach = bisect.bisect_right(starts, baseline)
        work += reach
        if work > MARK_MAX_WORK:
            break
        near: list[float] = []
        for x in sorted(x for _, end, x in spans[:reach] if end >= baseline):
            if not near or x - near[-1] > POSITION_TOLERANCE:
                near.append(x)
        if len(near) < len(row):
            continue
        ordered = sorted((x, half_at.get((x, y), 0.0), value) for y, x, value in row)
        subsets = [near] if len(near) == len(row) else []
        if not subsets:
            for side in (0, -1, 1):
                selected = []
                for pos, half, _ in ordered:
                    target = pos + side * (half + 2)
                    index = bisect.bisect_left(near, target)
                    closest = min(near[max(0, index-1):index+1], key=lambda mark: abs(mark - target))
                    if abs(closest - target) > max(6, half * 0.35):
                        break
                    selected.append(closest)
                if len(set(selected)) == len(row):
                    subsets.append(selected)
        for subset in subsets:
            gaps = sorted(right - left for left, right in zip(subset, subset[1:]))
            offsets = [pos - mark for (pos, _, _), mark in zip(ordered, subset)]
            if max(offsets) - min(offsets) > MARK_OFFSET_SPREAD * gaps[len(gaps) // 2]:
                continue
            if not all((index == 0 or subset[index - 1] < pos - half)
                       and (index == len(subset) - 1 or pos + half < subset[index + 1])
                       for index, (pos, half, _) in enumerate(ordered)):
                continue
            out += ruler_readings([(mark, value) for mark, (_, _, value) in zip(subset, ordered)])
    return out


def ruler_alignment(items: list[tuple[str, tuple[float, float] | None]],
                    drawn: list[list[tuple[list[tuple[float, float]], Any]]],
                    centred: list[tuple[str, tuple[float, float] | None]] | None = None,
                    marks: list[tuple[float, float, float]] | None = None,
                    half_widths: list[float] | None = None) -> tuple[bool, str]:
    """Whether every signal contour's x extent is the locus span a ruler maps: each end within
    ALIGN_TOLERANCE of the span (label anchors sit beside their ticks by up to about that much;
    rulers() admits only rulers whose own fit misses no label by more than CHAIN_RESIDUAL), a
    point contour's ends also up to one sample pitch inside (_extents: vertices at bin centres or
    starts). Any ruler may supply the mapping (a main
    ruler beside an inset's finer one, rulers()), read at the labels' anchors or at their
    estimated middles (centred: labels centred on their ticks by hand) or at their tick marks
    (mark_rulers: labels written beside their ticks at a measured offset); with no ruler there is
    nothing to compare."""
    rows = rulers(items) + (rulers(centred) if centred is not None else [])
    marked = mark_rulers(centred, half_widths or [], marks) if centred is not None and marks else []
    if marked:
        positions = {value for row in marked for _, value in row}
        rows = marked + [row for row in rows if sum(value in positions for _, value in row) < 3]
    if not rows or not drawn:
        return True, ""
    extents = [[extent for points, bars in versions for extent in _extents(points, bars)] for versions in drawn]
    spans = []
    for row in rows:
        intercept, slope = ruler_fit(row) or (0.0, 0.0)
        if slope == 0:
            continue
        low, high = sorted((intercept + slope * (START - 1), intercept + slope * END))
        spans.append((low, high, ALIGN_TOLERANCE * (high - low)))
    for contour in extents:
        if not any(low - tol <= left <= low + tol + inset and high - tol - inset <= right <= high + tol
                   for low, high, tol in spans for left, right, inset in contour):
            left, right, _ = contour[0]
            low, high, _ = spans[0]
            return False, (f"the signal spans x {left:.1f}-{right:.1f}, but the ruler places the locus at "
                           f"{low:.1f}-{high:.1f}")
    return True, ""


# ---------------------------------------------------------------- the score

def parse_svg(svg_bytes: bytes) -> tuple[ET.Element | None, str]:
    """Parse with the standard library's expat (no external entities or DTDs are fetched, and
    its amplification limits stop entity expansion attacks); any failure is the delivery's."""
    try:
        root = ET.fromstring(svg_bytes)
    except Exception as exc:  # ParseError, LookupError (unknown encoding), ValueError, ...
        return None, f"output.svg is not parseable XML: {type(exc).__name__}: {exc}"[:300]
    if _local(root.tag).lower() != "svg":
        return None, f"root element is {_local(root.tag)!r}, not svg"
    return root, ""


def score_svg_bytes(svg_bytes: bytes, profile_for) -> SvgScoreResult:
    """Score a collected file against an independent window reference."""
    checks = {"non_empty": False, "valid_svg": False, "coordinate_evidence": False,
              "track_evidence": False, "graphical_evidence": False, "browser_provenance": False}
    if not svg_bytes or not svg_bytes.strip():
        return SvgScoreResult(0.0, checks, ["output.svg is missing or empty"])
    checks["non_empty"] = True
    root, problem = parse_svg(svg_bytes)
    if root is None:
        return SvgScoreResult(0.10, checks, [problem])
    checks["valid_svg"] = True
    try:
        # A single plain label cannot show three ticks or a signal. When
        # neither identity nor provenance is present, avoid sending an
        # arbitrarily long text run to the rasterizer for no possible credit.
        if len(root) == 1 and _local(root[0].tag) == 'text' and not len(root[0]):
            label = root[0].text or ''
            if not re.search(r'k[ -]?562', label, re.I) and not provenance_check([label])[0]:
                return SvgScoreResult(0.0, checks, ["isolated text without track or provenance evidence"])
        paint = Paint(root, root_viewport(root))
        shapes = {}
        items = rendered_text(root, paint=paint, shapes=shapes)
        coordinates = offset_labels(items)
        labels = [content for content, _ in items]
        checks["coordinate_evidence"], coordinate_note = coordinate_check(coordinates)
        checks["browser_provenance"], provenance_note = provenance_check(labels)
        direction, row = ruler_row(coordinates)
        half_widths, marks = [], []
        centred = offset_labels(rendered_text(root, centred=True, half_widths=half_widths, marks=marks, paint=paint))
        readings_at_marks = mark_rulers(centred, half_widths, marks)
        row = max(readings_at_marks, key=len, default=row) or max(rulers(coordinates), key=len, default=None)
        checks['track_evidence'], track_note = track_check(
            items, shapes, paint, locus_span(row), START, END, row or [], zip(centred, half_widths))
        checks["graphical_evidence"], signal_note, signal = signal_check(root, profile_for, direction, locus_span(row),
                                                                         reading_fit(row), items=items, paint=paint)
        if checks["graphical_evidence"] and checks["coordinate_evidence"]:
            checks["coordinate_evidence"], alignment_note = ruler_alignment(coordinates, signal.pop("drawn"), centred,
                                                                           marks, half_widths)
            if not checks["coordinate_evidence"]:
                coordinate_note = alignment_note
        signal.pop("drawn", None)
    except RecursionError:
        return SvgScoreResult(0.10, checks, ["output.svg is nested too deeply to score"])
    except (ValueError, ArithmeticError) as exc:
        return SvgScoreResult(0.10, checks, [f"output.svg could not be scored: {type(exc).__name__}: {exc}"[:300]])
    notes = [coordinate_note, track_note, signal_note, provenance_note]
    text_checks = (checks["coordinate_evidence"], checks["track_evidence"], checks["browser_provenance"])
    if not checks["graphical_evidence"]:
        # Without the signal the text checks earn nothing beyond v1.1's 0.20 base.
        score = 0.20 if any(text_checks) else 0.0
        return SvgScoreResult(score, checks, notes, signal)
    score = 0.20 + 0.20
    score += 0.25 if checks["coordinate_evidence"] else 0.0
    score += 0.20 if checks["track_evidence"] else 0.0
    score += 0.15 if checks["browser_provenance"] else 0.0
    if not all(checks.values()):
        score = min(score, 0.80)
    return SvgScoreResult(round(min(1.0, max(0.0, score)), 4), checks, notes, signal)


class Reference:
    def __init__(self, intervals: list[tuple[int, int, float]], zoom=None):
        self.zoom = zoom
        self.intervals = intervals
        start, end = WINDOW0
        values, covered = [0.0] * (end - start), [0] * (end - start)
        for left, right, value in intervals:
            for base in range(max(left, start), min(right, end)):
                values[base - start], covered[base - start] = value, 1
        self.values = values
        self.sums, self.counts = [0.0], [0]
        for value, flag in zip(values, covered):
            self.sums.append(self.sums[-1] + value)
            self.counts.append(self.counts[-1] + flag)

    def over(self, spans: list[tuple[int, int]]) -> dict[str, list[float]]:
        start = WINDOW0[0]
        out: dict[str, list[float]] = {"skip": [], "zero": [], "max": []}
        for left, right in spans:
            a, b = left - start, right - start
            total, count = self.sums[b] - self.sums[a], self.counts[b] - self.counts[a]
            out["skip"].append(total / count if count else 0.0)
            out["zero"].append(total / (b - a))
            out["max"].append(max(self.values[a:b]))
        return out
