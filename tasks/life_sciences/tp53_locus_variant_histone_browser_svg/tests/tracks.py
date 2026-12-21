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
MODIFIERS = r'(?:(?:overlapping|structural|sv|variant|vcf|encff960ssf|k562|called|in.window)[ -]+)*'
LOCAL = r'(?:in|within) (?:this |the )?(?:window|view|locus|region)\b'
EMPTY = re.compile(r'\b(?:no|zero|0)\s+(?:(?:out of|of)\s+\d[\d,]*\s+)?' + MODIFIERS
                   + NOUN + r'\b|\b' + NOUN + r'\s*[:=]\s*(?:0|none)\b|\bnone overlap|\b(?:0|none|zero) '
                   + LOCAL, re.I)
UNAVAILABLE = re.compile(r'\b(?:unavailable|not (?:loaded|read|available)|failed to (?:load|read)|file missing)\b', re.I)
KINDS = r'del(?:etion)?|dup(?:lication)?|bnd|breakend|inv(?:ersion)?|ins(?:ertion)?'
POSITIVE = re.compile(r'\b(?:[1-9]\d*|one|two|three)\s+' + MODIFIERS + r'(?:' + NOUN + '|(?:' + KINDS
                      + r')s?)\b|\b(?:vcf|' + NOUN + r')\s*[:=]\s*[1-9]\d*\b')
POSITION = re.compile(r'\b(?:(' + KINDS + r')\s*(?:[:@]|at)?\s*)?(?:chr17\s*:\s*)?(\d{5,9})'
                      r'(?:\s*[-–—]\s*(\d{5,9}))?\b', re.I)


def contradiction(text, start, end):
    text = re.sub(r'(?<=\d)[,\u00a0\u2009\u202f](?=\d)', '', text.lower())
    text = re.sub(r'\bk[ -]562\b', 'k562', text)
    nearby = re.search(r'\b(nearest|flanking|upstream|downstream)\b', text)
    event = re.search(r'\b(?:' + KINDS + r')\b', text)
    positioned = re.search(r'\b(?:variant|sv|call|breakpoint)\s*(?:at|[:@])\s*(?:chr17:)?\d', text)
    if (nearby and (VARIANT.search(text) or 'record' in text or 'call' in text)) or event or positioned:
        for match in POSITION.finditer(text):
            kind, first, last = match.groups()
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
    text = re.sub(r'\b(?:out of|of)\s+\d+\s+(?=' + MODIFIERS + NOUN + r'\b)', '', text)
    for clause in re.split(r'[,;()|]|\band\b', text):
        local = re.search(r'\b' + LOCAL, clause)
        if not local and re.search(r'genome.wide|whole.genome|total|screened|outside|elsewhere|scanned|checked', clause):
            continue
        if VARIANT.search(text) and re.search(r'\b[1-9]\d* ' + LOCAL, clause):
            return True
        if POSITIVE.search(clause):
            return True
        if re.search(r'\ban? (?:overlapping )?(?:' + KINDS + r')\b', clause) and not EMPTY.search(clause):
            return True
    return False


def track_check(items, shapes, paint, span, start, end):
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
        status = re.sub(r'\bindex\s+(?:is\s+)?(?:unavailable|not available|not loaded)\b', '', content, flags=re.I)
        if UNAVAILABLE.search(status) and (VARIANT.search(status) or UNAVAILABLE.fullmatch(status.strip())):
            return False, 'unavailable variant data is not an empty result'
        if (EMPTY.search(content) or re.fullmatch(r'\s*(?:none|empty)\s*', content, re.I)
                or (VARIANT.search(content) and re.search(r'\b(none|empty)\b|[:=]\s*0\b', content, re.I))):
            rows.append(pos[1])

    left, right = span[:2] if span else (paint.left, paint.left + paint.width)
    width = right - left
    lane_labels = [pos[1] for content, pos in items if pos and VARIANT.search(content)
                   and not re.search(r'histone|k27|bigwig', content, re.I)]
    panels = {}
    for elem, (low, top, high, bottom) in shapes.items():
        if (elem.tag.split('}')[-1] in {'rect', 'line', 'path'} and high - low >= 0.75 * width
                and bottom - top < 0.28 * paint.height
                and any(top - 15 <= row <= bottom + 15 for row in rows + lane_labels)):
            panels[elem] = (top, bottom)
    if not rows:
        aligned = {elem for elem in panels if not span or
                   max(abs(shapes[elem][0]-left), abs(shapes[elem][2]-right)) <= 0.08 * width}
        if not aligned or not paint.mask(aligned).getbbox():
            return False, 'track names without a visible variant result'
    bands = [(top - 4, bottom + 4) if bottom - top >= 5 else (top - 12, bottom + 12)
             for top, bottom in panels.values()]
    bands.extend((row - 15, row + 6) for row in rows)
    glyphs = {elem for elem, (low, top, high, bottom) in shapes.items()
              if elem not in panels and left <= (low + high) / 2 <= right
              and high - low < 0.72 * width and max(high - low, bottom - top) >= 2
              and any(upper <= (top + bottom) / 2 <= lower and bottom - top <= lower - upper + 6
                      for upper, lower in bands)}
    if glyphs and paint.mask(glyphs).getbbox():
        return False, 'visible marks in the variant lane contradict the window inventory'
    return True, 'K562 and H3K27ac identified; visible variant result agrees with the window inventory'
