"""Score a genome-browser SVG of the hg19 TP53 locus (v1.1's score_svg.py, rebuilt).

Weights are v1.1's: a 0.20 base, coordinates 0.25, track labels 0.20, signal geometry 0.20,
browser/build provenance 0.15, capped at 0.80 when any check fails. What differs from v1.1, and
why (task.toml's conversion notes give the measurements and the calibration cases):

- Rendered text only. The text checks read the content of <text> elements and their
  <tspan>/<textPath>/<a> children: each <text> is one label, and each <tspan> with its own x or y
  a label of its own at its own anchor, except that positioned single glyphs on one baseline join
  into one label (Matplotlib's mathtext writes "7.5725" and "x10^6" one glyph per <tspan>; a
  raised glyph is written after "^"). Text inside <defs>, <symbol>, <clipPath>, <mask>,
  <marker>, <pattern>, <title>, <desc>, <metadata>, <style>, <script> or <foreignObject>, or under
  display:none, visibility:hidden or collapse, a zero opacity, a zero font size, or with neither
  fill nor stroke painted, or in another XML namespace than SVG's, does not count; v1.1 searched
  every attribute value and all text, so hidden labels passed. Positions follow every
  coordinate change a renderer applies: transform attributes, a CSS transform in style, and a
  nested <svg>'s x, y and viewBox. Text styling
  resolves as CSS does (TextStyles): presentation attributes, then the SVG's <style> rules (type,
  *, .class and #id selectors, comma lists and descendant selectors, by specificity then order;
  other selector syntax and @-rules are ignored; one linear pass, at most 1,000 rules and 5
  million selector checks), then inline style, since the instruction leaves labels free of the
  signal's no-CSS rule. XML white space collapses as SVG lays text out; thin and no-break spaces
  are kept. Unpainted means none, transparent or a colour with a written zero alpha (a
  three-argument rgba() is opaque), for text, tick marks and signal.
- Track labels: the VCF lane takes v1.1's words or "SV"/"SVs"; the signal track's label must name
  the mark (H3K27ac, K27ac, H3K27 acetylation), where v1.1 took any label with "k562", "chip",
  "bigwig" or "histone", so a track labelled with another mark passed.
- Coordinates: "chr17", both locus ends (each within 5 bp, in any label), and a ruler of at least
  three distinct in-window positions, each from a label that writes exactly one in-window
  position, as the instruction states. A ruler is a row of such labels on one baseline whose
  positions rise or fall along x, or the longest chain of them across baselines (a staggered
  ruler) whose x rises or falls strictly with position, either only when its fit misses none by
  more than CHAIN_RESIDUAL of the span (rulers()), so notes listed in a column or at scattered x
  are none, and each also without its lowest and highest position (end labels kept inside the
  plot). v1.1 took any
  three in-window values and one end from all labels together, so the locus title plus one tick,
  or one annotation, passed. Positions are
  whole numbers of four or more digits (commas, no-break, thin and narrow no-break spaces as
  thousands separators removed, and plain spaces in a label that is only a space-grouped number;
  "7,572,000bp" reads as 7,572,000, where v1.1's regex backtracked to 757,200), numbers with a kb,
  kbp, Mb or Mbp unit or a k or M directly after them (7,575 kb; 7.575 M, as Matplotlib's
  EngFormatter writes), and numbers in scientific notation. A bare tick number counts at an
  axis-wide unit written as text in the same SVG: a scale multiplier label ("1e6", "x10^6"), a
  bracketed unit ("(Mb)", "[kb]"), a label that is only a unit, or a kb/Mb (kilobase/megabase)
  unit anywhere in a label naming a position axis (AXIS_WORD: position, coordinate, genomic,
  chr17, chromosome, locus) unless it directly follows a standalone number, so a quantity such as
  "19.26 kb" sets no unit, or a power-of-ten factor in such a label ("x10^6", "10^6", "1e6",
  "millions"). Not read: bare decimals with no unit written anywhere, Matplotlib's
  additive offset ("+7.57e6"), and ticks placed with dx-only <tspan>s, whose positions depend on
  glyph widths. v1.1 counted only integers of four or more digits. When the signal matches, its x
  extent must also be the locus span a ruler maps (ruler_alignment), read at the labels' anchors,
  at their estimated middles (labels centred on their ticks by hand) or at their drawn tick
  marks (labels written beside their ticks, each between its mark's neighbours at one offset),
  or the coordinate check fails: v1.1 never compared the ruler with the signal, so a ruler 1 kb
  off passed.
- Provenance: v1.1's terms (UCSC, genome browser, IGV, WashU, hg19, GRCh37), with
  "genome-browser" read as "genome browser".
- Signal: v1.1 compared 24 point samples by Pearson correlation with a hidden profile, which the
  one promoter peak decides. Here each candidate contour (a polyline, polygon or straight-segment
  path subpath, or the silhouette of co-baselined bars, after transforms) that meets the
  instruction's presentation minima (v1.1's: 12 samples as resolution() counts them, 400 x 30
  units, 8 heights at 0.1), is visibly drawn and lies on the canvas (at least half its points
  within the root viewport's height and its whole x extent within its width, the viewport
  starting at (0, 0) without a viewBox) is compared by Spearman rank correlation with the
  BigWig's profile of the window chr17:[7571650, 7590910) (0-based, half-open, 19,260 bp),
  computed here from the verifier's own BigWig, and matches at rho >= SIGNAL_MIN_RHO = 0.75. The
  best of these readings counts, each with uncovered bases skipped or counted as 0 and end
  padding along the zero line trimmed or kept (trimmed only where it lies past the locus the
  ruler maps, or without a ruler drops at most a tenth of the drawing), and read the way the
  drawing grows: bars and areas
  closed to a horizontal baseline must grow away from it (hanging charts downward), so a drawing
  inverted against its own baseline does not match, while an open line may be drawn either way up
  (|rho|):
  - area means in n equal bins of the contour's own x extent against the window's n bins, n its
    own number of samples within [MIN_BINS, MAX_BINS] = [24, 96];
  - samples drawn one per bin, which area means straddle: 24 to 96 evenly spaced vertices as the
    window's n bins, a polyline whose end vertex repeats its neighbour's height without it, a
    line drawn through extra points along its segments at its corners (Douglas-Peucker within
    CORNER_TOLERANCE, on the coarsest grid that redraws it), evenly spaced bars or a step
    contour's flat runs one sample per bar, bridged into touching bars below 24, and a step drawn
    with its steps halfway between samples (Matplotlib's step(where='mid')) at its samples;
  - fixed-size genomic bins with a partial end bin, 24 or more, over the genomic interval each
    bin covers against the BigWig's mean and maximum there (interval_rho), a point contour's
    vertices read as bin centres, bin starts with a closing vertex or bin ends with an opening
    one, and without end vertices that only extend it flat to the window's ends; the reading's
    limits keep a drawing from choosing where its samples sit.
  The direction is the ruler's: left to right, or only right to left when the ruler runs right
  to left (a reverse-strand view). The ruler is the largest row of at least three labels that
  each write one in-window position on one baseline, so position notes elsewhere do not count;
  with no such row or an ambiguous one the ruler chain across baselines decides (a staggered
  ruler), and without one both directions are read.
- Bars count when axis-aligned after their transforms in either edge pairing (v1.1 rejected bars
  drawn under rotate(-90)) and group by baseline (ends within BAR_BASELINE_TOLERANCE = 0.15 units
  share one) and by the stroke set on them or an ancestor, as the instruction words it ("the same
  explicit stroke value"); v1.1 gave unset rects the stroke none and kept panels, so a panel on
  the plot baseline merged into the bars. Bars above and below one line are one signal (a
  two-sided log10 chart), read as the signed silhouette and as either side alone. Each group is
  read with and without each of four rect filters, its best reading counting: rects wider than
  half its x extent (a track background), full-height rects over 4 times the median bar width
  (panels, stripes), thin full-height rects over or between other bars (gridlines), and rects outside the
  locus as the ruler row maps it (SPAN_TOLERANCE of the span plus the fit's largest residual: a
  legend swatch). A contour's x positions merge within POSITION_TOLERANCE = 0.15 units, so bars
  whose x and width were rounded apart count once per bar. Opacity on signal shapes and groups
  reads as on text ("90%" is 0.9).
- One signal: the signal matches only when every contour that meets the minima matches on its
  own (a filled polygon and its outline both do), at most MAX_CANDIDATES = 20 of them (v1.1's
  limit, kept to bound the work); taking the best contour let a shotgun of blind curves pass.
  Steps that remove geometry or pick one reading are read with and without them; the steps that
  stay destructive defend a demonstrated fabrication or apply a stated rule: this every-contour
  rule and the 20-contour limit, one direction under a clear ruler (a mirrored signal), the
  interval reading's limits (blind promoter zooms and fixed-size bins), the orientation of bars
  and closed areas, the viewport and the ruler alignment (drawn views that misstate the signal),
  and the instruction's visibility, rendered-text and presentation minima. Occlusion, labels on
  the canvas and the VCF lane's content are not checked.
- The text checks count only when the signal matches: without a matching signal an SVG gets at
  most the 0.20 base (v1.1 gave up to 0.80 for text alone, so an empty <svg> with one attribute
  of keywords scored 0.8).
- Every problem with the delivered bytes (not XML, an unknown declared encoding, a wrong root,
  an unparseable number) is a scored failure; v1.1 raised on an unknown encoding. A viewBox that
  does not parse counts as absent and an unreadable preserveAspectRatio as the default, as
  renderers treat them. A written number longer than NUMBER_MAX_CHARS = 20 characters is no
  position, and the axis-title unit search makes one pass, so pathological labels score in
  seconds; the readings that resample bars or steps count their samples before building them
  and stop at their limits, so a tiny pitch beside a wide gap cannot exhaust memory. Any other
  error while scoring is a failure scored 0.10 with its reason, so every delivery ends in a
  reward.

Unchanged from v1.1: an empty or whitespace-only file scores 0; bytes that are not XML or whose
root is not <svg> score 0.10; a valid SVG that passes no core check scores 0.
"""

from __future__ import annotations

import bisect
import heapq
import math
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from typing import Any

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

TEXT_ROOT_STATE = {
    "visibility": "visible", "opacity": 1.0, "fill": "black", "stroke": "none",
    "fill-opacity": "1", "stroke-opacity": "1", "font-size": "16", "text-anchor": "start",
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
        if key in own:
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
    only dx or dy continues the run after a space. Positioned single glyphs on one baseline join
    into one label (_joined_glyphs)."""
    runs: list[tuple[list[str], tuple[float, float], float, list[float], str]] = [
        ([], _anchor(top), _font_px(top_state), _x_list(top), top_state.get("text-anchor", "start"))]
    stack: list[tuple[str, Any, Any, Any]] = [("enter", top, top_state, top_chain)]
    while stack:
        kind, item, state, chain = stack.pop()
        if kind == "run":
            x, y, size, xs, text_anchor = item
            previous = runs[-1][1]
            runs.append(([], (previous[0] if x is None else x, previous[1] if y is None else y), size, xs, text_anchor))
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
                if x is not None or y is not None:
                    run_state = child_state or state
                    stack.append(("run", (x, y, _font_px(run_state), _x_list(child),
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
                x, y = _first_number(child.get("x")), _first_number(child.get("y"))
                break
    return (x or 0.0, y or 0.0)


def rendered_text(root: ET.Element, centred: bool = False, half_widths: list[float] | None = None,
                  marks: list[tuple[float, float, float]] | None = None) -> list[tuple[str, tuple[float, float] | None]]:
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
        if tag == "line" and marks is not None and matrix is not None and _stroked(derived):
            try:
                ends = [(_length(elem.get(f"x{k}")) or 0.0, _length(elem.get(f"y{k}")) or 0.0) for k in (1, 2)]
                (x1, y1), (x2, y2) = _transform_points(ends, matrix)
            except (ValueError, OverflowError):
                continue
            if abs(x1 - x2) <= POSITION_TOLERANCE and y1 != y2:
                marks.append(((x1 + x2) / 2, min(y1, y2), max(y1, y2)))
            continue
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


def track_check(labels: list[str]) -> tuple[bool, str]:
    lowered = re.sub(r"\s+", " ", " ".join(labels)).lower()
    has_variant = (any(term in lowered for term in ("vcf", "variant", "snv", "encff960ssf", "structural"))
                   or re.search(r"\bsvs?\b", lowered) is not None)
    has_signal = re.search(r"k27[ _-]?ac", lowered) is not None      # H3K27ac, K27ac, H3K27 acetylation
    if has_variant and has_signal:
        return True, "variant and H3K27ac track labels are rendered"
    missing = [name for name, ok in (("variant/VCF", has_variant), ("H3K27ac/BigWig", has_signal)) if not ok]
    return False, "no rendered " + " or ".join(missing) + " track label"


def provenance_check(labels: list[str]) -> tuple[bool, str]:
    lowered = re.sub(r"[\s-]+", " ", " ".join(labels)).lower()
    if any(term in lowered for term in ("ucsc", "genome browser", "igv", "washu", "hg19", "grch37")):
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
    ordered = sorted(ends)
    groups, start = [], 0
    for index in range(1, len(ordered) + 1):
        if index == len(ordered) or ordered[index][0] - ordered[start][0] > BAR_BASELINE_TOLERANCE:
            members = ordered[start:index]
            groups.append((members[len(members) // 2][0], [member[1:] for member in members]))
            start = index
    return groups


BAR_READING_MIN = 12          # evenly spaced bars read one sample per bar from this many
BAR_PITCH_SPREAD = 0.25       # bar centres within this fraction of the mean pitch count as even
SPAN_TOLERANCE = 0.02         # of the ruler's locus span: rects further outside it are not bars


def bar_samples(bars: list[tuple[float, float, float]], zero: float) -> list[float] | None:
    """The tips of BAR_READING_MIN to MAX_BINS evenly spaced bars, in x order, one sample per bar;
    None otherwise. Even spacing: each gap between neighbouring bar centres is a whole number of
    pitches (the median gap), within BAR_PITCH_SPREAD of a pitch, so a bin whose bar was left out
    (a zero value drawn as nothing) reads as a zero sample at the zero line. Bars narrower than
    their bins leave gaps that the silhouette reads as extra samples: 26 bin maxima with 20 % gaps
    read as 51 area bins, rho 0.700; one sample per bar, 0.983."""
    if len(bars) < BAR_READING_MIN:
        return None
    ordered = sorted(bars, key=lambda bar: bar[0] + bar[1])
    centres = [(left + right) / 2 for left, right, _ in ordered]
    gaps = [right - left for left, right in zip(centres, centres[1:])]
    pitch = sorted(gaps)[len(gaps) // 2]
    if pitch <= 0:
        return None
    total = 1
    steps_of = []
    for gap in gaps:
        steps = round(gap / pitch)
        if steps < 1 or abs(gap - steps * pitch) > BAR_PITCH_SPREAD * pitch:
            return None
        total += steps
        if total > MAX_BINS:            # checked before any list is built: a tiny pitch and one wide gap
            return None
        steps_of.append(steps)
    samples = [ordered[0][2]]
    for steps, bar in zip(steps_of, ordered[1:]):
        samples += [zero] * (steps - 1) + [bar[2]]
    return samples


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


def signal_candidates(root: ET.Element, span: tuple[float, float, float] | None = None
                      ) -> list[tuple[str, list[tuple[list[tuple[float, float]], list[float] | None,
                                                      tuple[list[tuple[float, float, float]], float] | None,
                                                      str | None]]]]:
    """Every contour that could be the signal: (source, versions), each version (x-monotone
    points, the tips of evenly spaced bars or None, the drawn bars as (left, right, tip) with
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
                    bars.setdefault(key, []).append((baseline, left, right, tip, inside))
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
                    versions = [(contour, bar_samples(*drawn) if drawn else None, drawn, side)]
                    middle = _mid_step_points(contour) if drawn else None
                    if middle:
                        versions.append((middle, None, None, side))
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
                versions += _bar_versions(members + below, baseline, "up")
                versions += _bar_versions(below, below_baseline, "down")
            versions += _bar_versions(members, baseline, direction)
            if versions:
                candidates.append(("rect-group", versions))
    return candidates


def _bar_versions(members: list[tuple], baseline: float, direction: str) -> list[tuple]:
    """A bar group's versions, one per distinct combination of its rect filters."""
    versions, seen = [], set()
    for aligned in _filtered_bars(members, baseline):
        key = tuple(aligned)
        if aligned and key not in seen:
            seen.add(key)
            versions.append((_bar_contour(aligned, baseline, direction), bar_samples(aligned, baseline),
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


def area_means(points: list[tuple[float, float]], bins: int) -> list[float]:
    """Mean height of an x-monotone polyline in `bins` equal bins of its own x extent (exact)."""
    low, high = points[0][0], points[-1][0]
    width = (high - low) / bins
    sums = [0.0] * bins
    for (x1, y1), (x2, y2) in zip(points, points[1:]):
        if x2 <= x1:
            continue
        first = min(bins - 1, max(0, int((x1 - low) / width)))
        last = min(bins - 1, max(0, int((x2 - low) / width)))
        slope = (y2 - y1) / (x2 - x1)
        for index in range(first, last + 1):
            left = max(x1, low + index * width)
            right = min(x2, high if index == bins - 1 else low + (index + 1) * width)
            if right <= left:
                continue
            sums[index] += (y1 + slope * (left - x1) + y1 + slope * (right - x1)) / 2 * (right - left)
    return [total / width for total in sums]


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


VERTEX_SPACING = 0.25    # vertex gaps within this fraction of their mean count as even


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


def vertex_samples(points: list[tuple[float, float]]) -> list[float] | None:
    """The heights of a point contour of MIN_BINS to MAX_BINS evenly spaced vertices, read as
    its own samples of the window's bins (one vertex per bin, at its centre or spread end to
    end), or None for a step contour or another shape. Area means in bins of the contour's own
    extent straddle such samples: 25 bin means drawn as a polyline, log scale, rho 0.745."""
    if not MIN_BINS <= len(points) <= MAX_BINS or points[-1][0] - points[0][0] <= 0:
        return None
    distinct, step = _positions(points)
    if step or distinct != len(points):
        return None
    gaps = [right[0] - left[0] for left, right in zip(points, points[1:])]
    mean = sum(gaps) / len(gaps)
    if any(abs(gap - mean) > VERTEX_SPACING * mean for gap in gaps):
        return None
    return [y for _, y in points]


def bins_for(points: list[tuple[float, float]]) -> int:
    """Compare at the contour's own resolution, within [MIN_BINS, MAX_BINS]."""
    return max(MIN_BINS, min(MAX_BINS, resolution(points)))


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


_REFERENCE_CACHE: dict[int, dict[str, list[float]]] = {}


INTERVAL_MIN_SAMPLES = 24       # coarser fixed-size bins are left to the bin readings
INTERVAL_MAX_SAMPLES = 5_000    # contours with more drawn samples are read by bins only
EVEN_SPREAD = 0.02              # centres this close to an even grid (share of the pitch) lie on it


def _oriented(rho: float, sign: int | None) -> float:
    """A rank correlation of screen heights (y grows downward) as the drawing's: |rho| for an open
    line, which may be drawn either way up; for bars or an area closed to a baseline, rho with
    values growing away from it (sign -1 upward, +1 hanging), so a drawing inverted against its
    own baseline does not match."""
    return abs(rho) if sign is None else sign * rho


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


def fixed_size_bins(centres: list[float]) -> bool:
    """Whether sorted sample centres are fixed-size genomic bins with a partial end bin: every
    sample but the first and last evenly spaced, no bin missing, each end sample at most one
    pitch from its neighbour and at least one end off the grid (equal bins are not)."""
    if len(centres) < 4:
        return False
    pitch = _grid_pitch(centres[1:-1])
    if pitch is None:
        return False
    tolerance = max(EVEN_SPREAD * pitch, 1.0)
    ends = (centres[1] - centres[0], centres[-1] - centres[-2])
    return all(0 < gap <= pitch + tolerance for gap in ends) and any(abs(gap - pitch) > tolerance for gap in ends)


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


def interval_rho(spans: list[tuple[float, float, float]], profile_for, direction: str,
                 ruler: tuple[float, float] | None, centres: list[float], sign: int | None = None) -> tuple[float, str]:
    """Fixed-size genomic bins read as drawn: each sample (x span, height) against the BigWig
    over the genomic interval its span covers, by |Spearman rho| over the interval means (either
    gap convention) and maxima. x maps to the window by the ruler row's fit (intercept, slope of
    x on position; reading_fit), or without a ruler row by the samples' own x extent (either
    direction); the first and last spans run to the window's ends.

    Bins of a fixed size rarely divide the window, so a partial end bin shifts every bin edge
    off the equal bins the bin readings use (covered-base means in 700-bp aligned bins: rho
    0.734 by bins, 0.999 by intervals). Each limit below keeps blind drawings from gaining
    chances: only fixed-size bins with a partial end bin (fixed_size_bins), since equal bins are
    read by the bin readings already and bins of free widths let a drawing put its samples where
    it guesses the peak is (a few wide background bins and many narrow ones shaped as a peak
    over the promoter, from gene knowledge alone, pass in up to 100 % of draws); at least
    INTERVAL_MIN_SAMPLES samples; an end bin under half a bin left out, since it puts one free
    sample at the promoter; the ruler's mapping alone when there is a ruler row; and no reading
    when the mapped samples stop more than a bin short of either window end, since an end bin
    would then stretch over unread data (narrow bars over the promoter under a stretched
    ruler)."""
    over = getattr(profile_for, "over", None)
    centres = sorted(centres)
    if (over is None or not INTERVAL_MIN_SAMPLES <= len(spans) <= INTERVAL_MAX_SAMPLES
            or not fixed_size_bins(centres)):
        return 0.0, ""
    pitch = _grid_pitch(centres[1:-1])
    if any(right - left > pitch + max(EVEN_SPREAD * pitch, 1.0) for left, right, _ in spans):
        return 0.0, ""          # a sample wider than a bin: not fixed-size bins
    spans = sorted(spans)
    if centres[-1] - centres[-2] < 0.75 * pitch:        # a last bin under half a bin
        spans = spans[:-1]
    if centres[1] - centres[0] < 0.75 * pitch:
        spans = spans[1:]
    start, end = WINDOW0
    low, high = min(left for left, _, _ in spans), max(right for _, right, _ in spans)
    if high <= low:
        return 0.0, ""
    if ruler is not None and ruler[1] != 0:
        maps = [("ruler", lambda x: (x - ruler[0]) / ruler[1] - 1)]
    else:
        maps = []
        if direction != "reversed":
            maps.append(("x extent", lambda x: start + (x - low) / (high - low) * (end - start)))
        if direction != "forward":
            maps.append(("x extent, reversed", lambda x: end - (x - low) / (high - low) * (end - start)))
    best, how = -1.0, ""
    for name, genomic in maps:
        placed = sorted((min(genomic(left), genomic(right)), max(genomic(left), genomic(right)), height)
                        for left, right, height in spans)
        widths = sorted(right - left for left, right, _ in placed)
        reach = widths[len(widths) // 2]
        if abs(placed[0][0] - start) > reach or abs(placed[-1][1] - end) > reach:
            continue
        cuts, heights = [], []
        for index, (left, right, height) in enumerate(placed):
            left = start if index == 0 else max(start, min(end - 1, round(left)))
            right = end if index == len(placed) - 1 else max(left + 1, min(end, round(right)))
            cuts.append((left, right))
            heights.append(height)
        means = _quantized(heights)
        for summary, profile in over(cuts).items():
            rho = _oriented(spearman(means, profile), sign)
            if rho > best:
                best, how = rho, f"{len(spans)} samples over their genomic intervals ({name}, {summary})"
    return (best, how) if how else (0.0, "")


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


def candidate_rho(points: list[tuple[float, float]], profile_for, direction: str = "forward",
                  samples: list[float] | None = None,
                  bars: tuple[list[tuple[float, float, float]], float] | None = None,
                  ruler: tuple[float, float] | None = None, side: str | None = None) -> tuple[float, str]:
    """Best Spearman rho of the contour's bin means against the BigWig's, over the gap
    conventions, the padding trim and, for evenly spaced point contours and bars, the vertices or
    bar tips read as their own samples, read in the ruler's direction (ruler_direction: left to
    right, right to left, or either); profile_for(n) gives the BigWig bins. Bars and areas closed
    to a baseline (side "up" or "down") must grow away from it; an open line is read either way
    up (|rho|)."""
    sign = {"up": -1, "down": 1}.get(side or "")
    readings = []
    versions = [(version, contour) for version, contour in enumerate(trimmed_versions(points))
                if not version or _trim_counts(contour, points, ruler)]
    for version, contour in versions:
        trimmed = ", end padding trimmed" if version else ""
        bins = bins_for(contour)
        readings.append((f"{bins} bins", bins, _quantized(area_means(contour, bins)), trimmed))
        shapes = [contour]
        if len(contour) > 2 and math.isclose(contour[-1][1], contour[-2][1], rel_tol=0, abs_tol=1e-7):
            shapes.append(contour[:-1])       # bin starts and a closing vertex at the window's end
        if len(contour) > 2 and math.isclose(contour[0][1], contour[1][1], rel_tol=0, abs_tol=1e-7):
            shapes.append(contour[1:])        # an opening vertex at the window's start and bin ends
        for shape in shapes:
            vertices = vertex_samples(shape)
            if vertices is not None:
                readings.append((f"{len(vertices)} vertices as bins", len(vertices), _quantized(vertices), trimmed))
        grid = corner_grid(contour)
        if grid is not None:
            count, on_grid = grid
            corner_bins = max(MIN_BINS, min(MAX_BINS, count))
            if corner_bins != bins:          # area means at the line's own sample count
                readings.append((f"{corner_bins} bins", corner_bins, _quantized(area_means(contour, corner_bins)), trimmed))
            if on_grid is not None:
                readings.append((f"{count} corners as bins", count, _quantized(on_grid), trimmed))
    if samples is not None:
        # the bars bridged into a step of one slot each, read as touching bars are: fewer than
        # MIN_BINS bars at MIN_BINS bins, so gaps between bars cost and gain nothing
        count = len(samples)
        bins = max(MIN_BINS, min(MAX_BINS, count))
        if bins == count:
            readings.append((f"{count} bars as bins", count, _quantized(samples), ""))
        else:
            bridged = [point for index, value in enumerate(samples) for point in ((index, value), (index + 1, value))]
            readings.append((f"{count} bars bridged, {bins} bins", bins, _quantized(area_means(bridged, bins)), ""))
    best, how = -1.0, ""
    for reading, count, means, trimmed in readings:
        for gaps, profile in profile_for(count).items():
            orders = [("left-to-right", means)] if direction != "reversed" else []
            if direction != "forward":
                orders.append(("reversed", means[::-1]))
            for order, oriented in orders:
                rho = _oriented(spearman(oriented, profile), sign)
                if rho > best:
                    best = rho
                    how = f"{reading}, {gaps} gaps, {order}{trimmed}"
    if bars:
        filled = _filled_bars(*bars)
        spans_read = [(filled, [(left + right) / 2 for left, right, _ in filled])]
    else:
        spans_read = [read for _, contour in versions if not _positions(contour)[1]
                      for read in _point_spans(contour)]
    for spans, centres in spans_read:
        rho, reading = interval_rho(spans, profile_for, direction, ruler, centres, sign)
        if reading and rho > best:
            best, how = rho, reading
    return best, how


VIEWPORT_TOLERANCE = 0.01   # of the root viewport's width or height: points further outside are not drawn
VIEWPORT_SHARE = 0.5        # a signal contour with less than this share of its points inside is not drawn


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
    """Whether the contour is drawn on the canvas: at least VIEWPORT_SHARE of its points inside the
    root viewport's y range (a tall peak clipped at the top still counts), and its whole x extent,
    as drawn or without end padding (trimmed_versions), inside its x range (a track running off
    the canvas's side loses part of the window: root_width_900_signal_to_1500). The slack is
    VIEWPORT_TOLERANCE of the viewport's size, or of the contour's own extent along an unbounded
    axis."""
    if not points:
        return True
    x0, y0, width, height = viewport
    xs, ys = [x for x, _ in points], [y for _, y in points]
    slack_x = VIEWPORT_TOLERANCE * (width if math.isfinite(width) else max(xs) - min(xs))
    slack_y = VIEWPORT_TOLERANCE * (height if math.isfinite(height) else max(ys) - min(ys))
    if sum(y0 - slack_y <= y <= y0 + height + slack_y for y in ys) < VIEWPORT_SHARE * len(points):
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


def signal_check(root: ET.Element, profile_for, direction: str = "forward",
                 span: tuple[float, float, float] | None = None,
                 ruler: tuple[float, float] | None = None) -> tuple[bool, str, dict[str, Any]]:
    """Every contour meeting the presentation minima must match (see the module docstring) and lie
    inside the root viewport."""
    graphical = sum(_local(elem.tag) in GRAPHICAL_TAGS for elem in root.iter())
    viewport = root_viewport(root)
    matched: list[tuple[float, str, str]] = []
    drawn: list[list[tuple[list[tuple[float, float]], Any]]] = []
    count = outside = 0
    for source, versions in signal_candidates(root, span):
        readable = [version for version in versions if eligible(version[0])]
        if not readable:
            continue
        count += 1
        if count <= MAX_CANDIDATES:           # past the limit nothing counts; skip the work
            if not any(_inside(version[0], viewport) for version in readable):
                outside += 1
                matched.append((0.0, source, "outside the root viewport"))
                continue
            rho, how = max(candidate_rho(points, profile_for, direction, samples, bars, ruler, side)
                           for points, samples, bars, side in readable)
            matched.append((rho, source, how))
            drawn.append([(points, bars) for points, _, bars, _ in readable])
    best = max(matched, default=(0.0, "", ""))
    worst = min(matched, default=(0.0, "", ""))
    passing = sum(rho >= SIGNAL_MIN_RHO for rho, _, _ in matched)
    info = {"best_rho": round(best[0], 4), "worst_rho": round(worst[0], 4), "source": worst[1],
            "convention": worst[2], "eligible_candidates": count, "matching_candidates": passing,
            "graphical_elements": graphical, "threshold": SIGNAL_MIN_RHO, "ruler_direction": direction,
            "drawn": drawn}
    if count > MAX_CANDIDATES:
        return False, (f"{count} signal-like contours, more than {MAX_CANDIDATES}: none counts"), info
    if outside:
        return False, (f"{outside} of {count} signal-like contour(s) lie outside the root viewport, "
                       f"so they are not drawn"), info
    if count and passing == count:
        return True, (f"signal geometry matches the BigWig window ({count} signal-like contour(s), "
                      f"lowest Spearman {worst[0]:.3f} >= {SIGNAL_MIN_RHO}; {worst[1]}, {worst[2]})"), info
    if passing:
        return False, (f"{passing} of {count} signal-like contours match the BigWig window, and every one "
                       f"must (one signal contour; lowest Spearman {worst[0]:.3f} < {SIGNAL_MIN_RHO})"), info
    return False, (f"no signal geometry matches the BigWig window (best Spearman {best[0]:.3f} < "
                   f"{SIGNAL_MIN_RHO}; {count} eligible candidate(s), {graphical} graphical element(s))"), info


ALIGN_TOLERANCE = 0.03   # of the locus span the ruler maps
TICK_MARK_REACH = 24.0   # user units (1.5 em of a 16-px label): a vertical line ending this close to a label row's baseline is a tick mark
MARK_MAX_WORK = 5_000_000   # marks checked against label rows per SVG; rows past it are not read at their marks
MARK_OFFSET_SPREAD = 0.25   # of the tick-mark pitch: labels beside their marks keep one offset within this


def mark_rulers(labels: list[tuple[str, tuple[float, float] | None]], half_widths: list[float],
                marks: list[tuple[float, float, float]]) -> list[list[tuple[float, int]]]:
    """Each row of tick labels read at its tick marks. labels are the rendered labels at their
    estimated middles, half_widths their estimated half-widths, marks the vertical <line>s drawn
    (rendered_text: through the same styles, stylesheet and non-rendered containers as the labels;
    ticks drawn as <path>s are not read). When as many distinct mark
    positions reach within TICK_MARK_REACH of the row's baseline as the row has labels, the labels
    in x order take the marks' x in order, read as a row is (ruler_readings), because a label
    written beside its tick at a hand-measured offset ("7,575,000|",
    ucsc_labels_left_of_ticks_measured) is read off its position at its anchor and its middle
    alike. The pairing holds only when every label lies between its mark's neighbouring marks
    and all labels sit at one offset from their marks (within MARK_OFFSET_SPREAD of the marks'
    pitch), as labels placed beside their ticks by one rule do: labels drawn at another scale
    than their marks, or a mark pitch off, are no such ruler (labels_drift_1600_scale_marks_correct),
    and a ruler whose marks sit with its misplaced labels stays misplaced (ruler_off_1kb_tick_marks).
    The marks are indexed by where their reach starts, rows of fewer than RULER_ROW_MIN labels are
    not looked up, and the lookups stop after MARK_MAX_WORK marks checked (mark_flood_150k)."""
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
        if len(near) != len(row):
            continue
        ordered = sorted((x, half_at.get((x, y), 0.0), value) for y, x, value in row)
        gaps = sorted(right - left for left, right in zip(near, near[1:]))
        offsets = [x - mark for (x, _, _), mark in zip(ordered, near)]
        if max(offsets) - min(offsets) > MARK_OFFSET_SPREAD * gaps[len(gaps) // 2]:
            continue
        if not all((index == 0 or near[index - 1] < x - half) and (index == len(near) - 1 or x + half < near[index + 1])
                   for index, (x, half, _) in enumerate(ordered)):
            continue
        out += ruler_readings([(mark, value) for mark, (_, _, value) in zip(near, ordered)])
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
    rows = (rulers(items) + (rulers(centred) if centred is not None else [])
            + (mark_rulers(centred, half_widths or [], marks) if centred is not None and marks else []))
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
    """profile_for(n) returns the BigWig's bins for n bins (reference_bins on the window)."""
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
        items = rendered_text(root)
        labels = [content for content, _ in items]
        checks["coordinate_evidence"], coordinate_note = coordinate_check(items)
        checks["track_evidence"], track_note = track_check(labels)
        checks["browser_provenance"], provenance_note = provenance_check(labels)
        direction, row = ruler_row(items)
        checks["graphical_evidence"], signal_note, signal = signal_check(root, profile_for, direction, locus_span(row),
                                                                         reading_fit(row))
        if checks["graphical_evidence"] and checks["coordinate_evidence"]:
            half_widths: list[float] = []
            marks: list[tuple[float, float, float]] = []
            centred = rendered_text(root, centred=True, half_widths=half_widths, marks=marks)
            checks["coordinate_evidence"], alignment_note = ruler_alignment(items, signal.pop("drawn"), centred,
                                                                           marks, half_widths)
            if not checks["coordinate_evidence"]:
                coordinate_note = alignment_note
        signal.pop("drawn", None)
    except RecursionError:
        return SvgScoreResult(0.10, checks, ["output.svg is nested too deeply to score"])
    except Exception as exc:   # last resort: every delivery ends in a scored failure with its reason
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
    """The window's BigWig signal as the signal readings compare with it: called with n, its
    means in n equal bins (reference_bins, cached); over(spans), its means with either gap
    convention and its maxima over the given 0-based half-open genomic spans."""

    def __init__(self, intervals: list[tuple[int, int, float]]):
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
        self.cache: dict[int, dict[str, list[float]]] = {}

    def __call__(self, bins: int) -> dict[str, list[float]]:
        if bins not in self.cache:
            self.cache[bins] = reference_bins(self.intervals, bins)
        return self.cache[bins]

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


def reference_bins(intervals: list[tuple[int, int, float]], bins: int) -> dict[str, list[float]]:
    """BigWig mean signal in `bins` equal bins of the 0-based window, two gap conventions:
    uncovered bases skipped ("skip"; a bin with no covered base is 0) or counted as 0 ("zero").
    Maxima are compared over fixed-size intervals only (Reference.over): a maximum profile here
    raises the blind-drawing rates."""
    start, end = WINDOW0
    length = end - start
    edges = [start + length * index // bins for index in range(bins + 1)]
    total = [0.0] * bins
    covered = [0] * bins
    for left, right, value in intervals:
        left, right = max(left, start), min(right, end)
        if right <= left or not math.isfinite(value):
            continue
        for index in range(bins):
            overlap = min(right, edges[index + 1]) - max(left, edges[index])
            if overlap > 0:
                total[index] += overlap * value
                covered[index] += overlap
    return {
        "skip": [t / c if c else 0.0 for t, c in zip(total, covered)],
        "zero": [t / (edges[i + 1] - edges[i]) for i, t in enumerate(total)],
    }
