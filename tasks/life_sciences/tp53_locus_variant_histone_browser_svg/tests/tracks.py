"""Visible track identity and empty-window evidence against the pinned call inventory."""

import hashlib
from pathlib import Path
import re

INVENTORY = Path(__file__).with_name('chr17.tsv').read_bytes()
if hashlib.sha256(INVENTORY + b'520\t0\n').hexdigest() != '8196ba557af0dc165cf35342358a37a261afccfb4ed06cb067f6277aa5bd1520':
    raise RuntimeError('Unexpected ENCFF960SSF window inventory')
RECORDS = [(int(start), int(end), kind.lower())
           for start, end, kind in (row.split() for row in INVENTORY.decode().splitlines())]
VARIANT = re.compile(r'\b(?:variants?|structural variations?|svs?|vcf|encff960ssf)\b', re.I)
NOUN = r'(?:calls?|variants?|records?|events?|hits?|svs?|overlaps?|breakpoints?|entries)'
MODIFIERS = r'(?:(?:overlapping|structural|sv|variant|vcf|encff960ssf|k562|called|local|in.window)[ -]+)*'
LOCAL = r'(?:in|within) (?:this |the )?(?:window|view|locus|region)\b'
LOCAL_RESULT = re.compile(r'\b(?:in|within|inside|overlaps?|overlapping|intersects?|intersecting)\s+'
                          r'(?:this |the )?(?:window|view|locus|region)\b|\b(?:here|local|locally|in.window)\b')
GLOBAL_RESULT = re.compile(r'\bcontext window\b|\bglobal(?:ly)?\b|\b(?:file|genome|chromosome)[ -]wide\b|\b(?:whole|entire|full) '
                           r'(?:file|genome|vcf|callset|chromosome)\b|\b(?:file|vcf|callset|dataset) '
                           r'(?:contains?|totals?|has)\b|\b(?:in|across|from) (?:the )?'
                           r'(?:file|vcf|callset|dataset)\b|\b(?:screened|scanned|checked|outside|elsewhere)\b|'
                           r'\bon chr(?:omosome)?\s*(?:\d+|x|y)\b')
EMPTY = re.compile(r'\b(?:no|zero|0)\s+(?:(?:out of|of)\s+\d[\d,]*\s+)?' + MODIFIERS
                   + NOUN + r'\b|\b' + NOUN + r'\s*[:=]\s*(?:0|none)\b|\bnone overlap|\b(?:0|none|zero) '
                   + LOCAL, re.I)
UNAVAILABLE = re.compile(r'\b(?:unavailable|not (?:loaded|read|available)|failed to (?:load|read)|file missing)\b', re.I)
KINDS = r'del(?:etion)?|dup(?:lication)?|bnd|breakend|inv(?:ersion)?|ins(?:ertion)?'
POSITIVE = re.compile(r'\b(?:[1-9]\d*|one|two|three)\s+' + MODIFIERS + r'(?:' + NOUN + '|(?:' + KINDS
                      + r')s?)\b|\b(?:vcf|' + NOUN + r')\s*[:=]\s*[1-9]\d*\b')
POSITION = re.compile(r'\b(?:(' + KINDS + r')\s*(?:[:@]|at)?\s*)?(?:chr17\s*:\s*)?(\d{5,9})'
                      r'(?:\s*[-–—]\s*(\d{5,9}))?\b', re.I)
FILE_SCOPE = r'(?:(?:file|genome|chromosome)[ -]wide|globally|(?:in|across) (?:the )?(?:file|vcf|callset|dataset)|screened|scanned|checked)'
DENOMINATOR = re.compile(r'\b(?:out of|of)\s+\d+\s+(?:' + FILE_SCOPE + r'\s+)?('
                         + MODIFIERS + NOUN + r')\b(?:\s+' + FILE_SCOPE + r'\b)?')


def without_denominators(text):
    def replace(match):
        numerator = re.search(r'\b(?:\d+|zero|one|two|three)\s*(?:' + MODIFIERS + r'(?:'
                              + NOUN + '|(?:' + KINDS + r')s?))?\s*$', text[:match.start()])
        return match[1] if numerator else match[0]

    return DENOMINATOR.sub(replace, text)


def parentheses(text):
    depth, start = 0, 0
    for index, character in enumerate(text):
        if character == '(':
            if depth == 0:
                start = index
            depth += 1
        elif character == ')' and depth:
            depth -= 1
            if depth == 0:
                yield start, index + 1


def outside_parentheses(text):
    masked = list(text)
    for start, end in parentheses(text):
        masked[start:end] = ' ' * (end - start)
    return ''.join(masked)


def split_statements(text, pattern):
    start = 0
    for boundary in re.finditer(pattern, outside_parentheses(text)):
        yield text[start:boundary.start()]
        start = boundary.end()
    yield text[start:]


def factual_clauses(text, inherited_global=False):
    """Separate asserted results from conditional rules before interpreting counts."""
    text = re.sub(r'(?<=\d)[,\u00a0\u2009\u202f](?=\d)', '', text.lower())
    text = text.replace('\u2010', '-').replace('\u2011', '-')
    text = re.sub(r'\bk[ -]562\b', 'k562', text)
    for sentence in split_statements(text, r'[;|]|[.!?](?=\s|$)|\b(?:but|however|whereas)\b'):
        conditional = re.search(r'\b(?:if|unless|would|could|might)\b|^\s*when\b|'
                                r'\b(?:shown|displayed|drawn|included)\s+when\b', outside_parentheses(sentence))
        for part in split_statements(sentence, r',|\s+[—–]\s+|\b(?:and|of which)\b|\bwith\s+(?=\d)'):
            clause = without_denominators(outside_parentheses(part).strip())
            scope = global_count(clause, inherited_global)
            if clause and not conditional:
                yield clause, scope
            for start, end in parentheses(part):
                child = part[start + 1:end - 1].strip()
                if not conditional or re.match(r'(?:here|result|observed)\s*:', child):
                    yield from factual_clauses(child, scope)


def global_count(clause, inherited=False):
    return not LOCAL_RESULT.search(clause) and (inherited or bool(GLOBAL_RESULT.search(clause)))


def positioned_contradiction(text, start, end):
    nearby = re.search(r'\b(nearest|flanking|upstream|downstream)\b', text)
    event = re.search(r'\b(?:' + KINDS + r')\b', text)
    positioned = re.search(r'\b(?:variant|sv|call|breakpoint)\s*(?:at|[:@])\s*(?:chr17:)?\d', text)
    call_annotation = VARIANT.search(text) or re.search(r'\b(?:records?|calls?|breakpoints?)\b', text)
    if (nearby and call_annotation) or event or positioned:
        for match in POSITION.finditer(text):
            kind, first, last = match.groups()
            if not kind and re.match(r'\s*bp\s+away\b', text[match.end():]):
                continue
            first, last = int(first), int(last) if last else None
            if first == start and last == end and not kind:
                continue
            if not kind and not nearby and not (start <= first <= end):
                continue
            code = 'bnd' if kind == 'breakend' else (kind or '')[:3]
            candidates = [(low, high) for low, high, category in RECORDS if not code or code == category]
            if 'nearest' in text and candidates:
                candidates = ([max((record for record in candidates if record[1] < start),
                                   key=lambda record: record[1], default=(-1, -1)),
                               min((record for record in candidates if record[0] > end), default=(-1, -1))])
            if not any(((first, last) == (low, high) if last else first in (low, high))
                       for low, high in candidates):
                return True
    return False


def contradiction(text, start, end):
    for clause, global_scope in factual_clauses(text):
        if positioned_contradiction(clause, start, end):
            return True
        if global_scope:
            continue
        if VARIANT.search(text) and re.search(r'\b[1-9]\d*\s+(?:' + LOCAL +
                                            r'|(?:overlap|intersect)(?:s)?\b)', clause):
            return True
        for count in POSITIVE.finditer(clause):
            if (re.fullmatch(r'breakpoints?\s*:\s*\d{5,9}', count[0])
                    and re.search(r'\b(nearest|flanking)\b', clause)):
                continue  # checked as a genomic position above
            prefix, suffix = clause[:count.start()].strip(), clause[count.end():].strip()
            if re.search(r'\b(?:at most|up to|no more than|fewer than|less than|maximum of)\s*$', prefix):
                continue
            caption = not prefix or re.fullmatch(r'(?:vcf|svs?|variants?|calls?|here|window|result)\s*[:=]', prefix)
            existential = re.search(r'\bthere (?:are|is|were|was)\s*$', prefix)
            asserted = re.match(r'(?:(?:are|were|is|was) )?(?:present|found|detected|identified|overlap|intersect)\b', suffix)
            if caption or existential or asserted or ':' in count[0] or '=' in count[0] or LOCAL_RESULT.search(clause):
                return True
        singular = re.search(r'\ban? (?:overlapping )?(?:' + KINDS + r'|sv|variant|call)\b', clause)
        if singular and not EMPTY.search(clause) and (
                re.search(r'\bthere is\s*$', clause[:singular.start()]) or
                re.match(r'\s+(?:(?:is|was) (?:present|found|detected)\b|overlaps?\b|' + LOCAL + ')',
                         clause[singular.end():])):
            return True
    return False


def empty_result(text):
    return any(not global_scope and (
        EMPTY.search(clause) or re.fullmatch(r'(?:(?:here|local|window|result)\s*:\s*)?(?:none|empty)', clause) or
        (VARIANT.search(clause) and re.search(r'\b(none|empty)\b|[:=]\s*0\b', clause)))
        for clause, global_scope in factual_clauses(text))


def lane_marks(glyphs, panels, shapes, paint, ruler, labels):
    """Distinguish lane annotations from localized variant marks in the final image."""
    if not glyphs:
        return False
    captions, annotations, keys = [], [], {}
    for (text, pos), half in labels:
        if not pos:
            continue
        annotations.append((*pos, half))
        if empty_result(text):
            captions.append((*pos, half))
        if re.fullmatch(KINDS, text, re.I):
            keys.setdefault(round(pos[1]), {})[text.lower()] = pos[0] - half
    # Repeated key symbols immediately to the left of distinct SV types
    # constitute a legend. A lone symbol or a mark away from its key does not.
    legend = {}
    for elem in glyphs:
        left, top, right, bottom = shapes[elem]
        if (elem.tag.split('}')[-1] not in ('rect', 'circle') or bottom - top > 24
                or abs(right - left - (bottom - top)) > 1):
            continue
        for y in range(round((top + bottom) / 2), round(bottom) + 5):
            for kind, x in keys.get(y, {}).items():
                if -2 <= x - right <= 10:
                    legend.setdefault(y, {})[kind] = elem
    swatches = {elem for row in legend.values() if len(row) >= 2 for elem in row.values()}
    ticks = {round(x) for x, _ in ruler}
    grid, fragments, backgrounds, marks = {}, {}, set(), set()
    # Axis end caps form a frame, including when the locus estimate
    # places just one of the caps inside the lane.
    caps = {(round(x), round(t), round(b)) for e, (x, t, r, b) in shapes.items()
            if x == r and e.tag.split('}')[-1] in ('line', 'path')}
    axes = [(l, y, r) for l, y, r, bottom in shapes.values() if bottom == y and r - l >= 100]
    for elem in glyphs - swatches:
        tag = elem.tag.split('}')[-1]
        left, top, right, bottom = shapes[elem]
        width = right - left
        # A caption background must enclose the empty-result text, not merely
        # share its row. Require low contrast below as well.
        if tag == 'rect' and any(top < y < bottom and left <= x - .8 * half and right >= x + .8 * half
                                 and width <= 4 * half for x, y, half in captions):
            backgrounds.add(elem)
            continue
        frames = [shapes[panel] for panel, (a, b) in panels.items()
                  if b - a >= 8 and abs(a - top) <= 1.5 and abs(b - bottom) <= 1.5]
        # A full-height accent flush with a panel edge is part of its border.
        if tag in ('line', 'rect', 'path') and any(
                width <= .01 * (r - l) and min(abs(l - left), abs(r - right)) <= 1
                for l, _, r, _ in frames):
            continue
        if tag in ('line', 'path') and width == 0 and any(
                abs(y - (top + bottom) / 2) <= 1 and min(abs(l - left), abs(r - right)) <= 1
                and all((round(x), round(top), round(bottom)) in caps for x in (l, r))
                for l, y, r in axes):
            continue
        column = round((left + right) / 2)
        if tag in ('line', 'rect', 'path') and width <= 2 and column in ticks:
            if frames:
                grid[elem] = column
                continue
            fragments.setdefault(column, []).append(elem)
        marks.add(elem)
    # A grid can stop above a caption and resume below it. Only join two
    # segments registered to the same tick, spanning the lane between them,
    # with a visible label in the gap. The rendered contrast test still applies.
    for column, group in fragments.items():
        if len(group) != 2:
            continue
        upper, lower = sorted(group, key=lambda elem: shapes[elem][1])
        _, top, _, gap_start = shapes[upper]
        _, gap_end, _, bottom = shapes[lower]
        if (any(abs(a - top) <= 1.5 and abs(b - bottom) <= 1.5 for a, b in panels.values())
                and any(gap_start < y < gap_end and abs(column - x) <= half for x, y, half in annotations)):
            for elem in group:
                marks.remove(elem)
                grid[elem] = column
    # A single vertical line is ambiguous even if it lands on a tick.
    if len(set(grid.values())) < 2:
        marks.update(grid)
    elif grid:
        # A pale grid can cross a dark stroke. Reject a high-contrast
        # marker, but do not treat a few crossing pixels as a whole mark.
        mask = paint.mask(grid, threshold=64)
        for elem in grid:
            left, top, right, bottom = shapes[elem]
            box = paint.box(left - 1, top, right + 1, bottom)
            if box[2] > box[0] and box[3] > box[1]:
                if mask.crop(box).histogram()[255] >= .15 * (box[3] - box[1]):
                    return True
    return bool((marks and paint.mask(marks).getbbox()) or
                (backgrounds and paint.mask(backgrounds, threshold=64).getbbox()))


def track_check(items, shapes, paint, span, start, end, ruler, labels_with_widths):
    if any(left <= end and right >= start for left, right, _ in RECORDS):
        raise RuntimeError('Empty-window verifier used for a nonempty window')
    labels = ' '.join(content.lower() for content, _ in items)
    if not re.search(r'k[ -]?562(?!\d)', labels) or not re.search(r'k27[ _-]?ac', labels):
        return False, 'missing visible K562 sample or H3K27ac signal identity'
    if any(re.search(r'\bh3k27me3\b', content, re.I) and not re.search(r'k27[ _-]?ac', content, re.I)
           for content, _ in items):
        return False, 'conflicting histone identity'
    names = [pos[1] for content, pos in items if pos and VARIANT.search(content)]
    if not names:
        return False, 'no visible VCF / structural variant identity'
    rows = []
    for content, pos in items:
        if contradiction(content, start, end):
            return False, 'visible variant annotation contradicts the call inventory'
        if not pos or not any(abs(pos[1] - name) <= 60 for name in names):
            continue
        for statement, _ in factual_clauses(content):
            status = re.sub(r'\bindex\s+(?:is\s+)?(?:unavailable|not available|not loaded)\b', '', statement)
            if UNAVAILABLE.search(status) and (VARIANT.search(status) or UNAVAILABLE.fullmatch(status.strip())):
                return False, 'unavailable variant data is not an empty result'
        if empty_result(content):
            rows.append(pos[1])

    left, right = span[:2] if span else (paint.left, paint.left + paint.width)
    width = right - left
    lane_labels = [pos[1] for content, pos in items if pos and VARIANT.search(content)
                   and not re.search(r'histone|k27|bigwig', content, re.I)]
    # Zoom-outs and legends repeat the track name. Exclude them only
    # when a separate in-window result exists. An unqualified second VCF
    # lane still needs checking for contradictory marks.
    if rows:
        context = [pos[1] for content, pos in items if pos and
                   re.search(r'\b(?:context|zoom.out|legend)\b', content, re.I)]
        lane_labels = [name for name in lane_labels if any(abs(name - row) <= 60 for row in rows)
                       or not any(abs(name - other) <= 60 for other in context)]
    panels = {}
    for elem, (low, top, high, bottom) in shapes.items():
        if (elem.tag.split('}')[-1] in {'rect', 'line', 'path'} and high - low >= 0.75 * width
                and bottom - top < 0.28 * paint.height
                and any(top - 15 <= row <= bottom + 15 for row in rows + lane_labels)):
            panels[elem] = (top, bottom)
    # If an empty-result label is inside a framed lane, don't extend
    # its search into adjacent panels such as the coordinate ruler.
    if rows:
        inside = {row for row in rows + lane_labels if any(a <= row <= b for a, b in panels.values())}
        panels = {elem: (a, b) for elem, (a, b) in panels.items()
                  if any(a <= row <= b or (row not in inside and a - 15 <= row <= b + 15)
                         for row in rows + lane_labels)}
    if not rows:
        aligned = {elem for elem in panels if not span or
                   max(abs(shapes[elem][0]-left), abs(shapes[elem][2]-right)) <= 0.08 * width}
        if not aligned or not paint.mask(aligned).getbbox():
            return False, 'track names without a visible variant result'
    if not span and panels:
        # A missing ruler already costs coordinate credit. Use the visible
        # lane edges to keep margin badges out of the variant interval.
        left = min(shapes[elem][0] for elem in panels)
        right = max(shapes[elem][2] for elem in panels)
    # Use actual framed lane interiors. A ruler tick that ends at the
    # outside edge of the frame is not an event inside it. Infer a band
    # from a label or a thin baseline only when no frame encloses it.
    frames = [(top, bottom) for top, bottom in panels.values() if bottom - top >= 5]
    bands = list(frames)
    bands.extend((top - 12, bottom + 12) for top, bottom in panels.values()
                 if bottom - top < 5 and not any(a <= top <= b for a, b in frames))
    bands.extend((row - 15, row + 6) for row in rows if not any(a <= row <= b for a, b in frames))
    glyphs = {elem for elem, (low, top, high, bottom) in shapes.items()
              if elem not in panels and left <= (low + high) / 2 <= right
              and high - low < 0.72 * width and max(high - low, bottom - top) >= 2
              and any(upper <= (top + bottom) / 2 <= lower and bottom - top <= lower - upper + 6
                      for upper, lower in bands)}
    if lane_marks(glyphs, panels, shapes, paint, ruler, labels_with_widths):
        return False, 'visible marks in the variant lane contradict the window inventory'
    return True, 'K562 and H3K27ac identified; visible variant result agrees with the window inventory'
