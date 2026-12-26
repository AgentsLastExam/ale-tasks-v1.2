"""Geometry checks for this two-layer board's KiCad plots and Excellon exports."""

import math
import re
from collections import Counter

from fabcheck import FabError, _FS


TOL = 0.01
FILL_TOL = 0.05
LAYERS = ('outline', 'copper_top', 'copper_bottom', 'mask_top', 'mask_bottom', 'silk_top', 'silk_bottom')


def near(first, second):
    return len(first) == len(second) and all(abs(left - right) <= TOL for left, right in zip(first, second))


def origins(probe):
    return [(0, 0), tuple(probe['aux_origin'])]


def box(points):
    xs, ys = zip(*points)
    return ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2, max(xs) - min(xs), max(ys) - min(ys))


def aperture(kind, params):
    if kind == 'C':
        return params[0], params[0]
    if kind in ('R', 'O'):
        return params[:2]
    if kind == 'RotRect':
        width, height, angle = params
        cosine, sine = abs(math.cos(math.radians(angle))), abs(math.sin(math.radians(angle)))
        return width*cosine + height*sine, height*cosine + width*sine
    if kind == 'RoundRect':
        radius = params[0]
        _, _, width, height = box(zip(params[1:9:2], params[2:9:2]))
        return width + 2*radius, height + 2*radius
    raise FabError(f'unsupported aperture {kind}')


def plot(text, origin=(0, 0)):
    """Page-frame strokes, flash/region envelopes and large copper polygons; ignore attribute order."""
    fmt = _FS.search(text)
    if not fmt or fmt[1] != 'L' or fmt[2] != 'A' or not text.rstrip().endswith('M02*'):
        raise FabError('incomplete or unsupported Gerber')
    scale = 25.4 if '%MOIN*%' in text else 1.0
    if scale == 1.0 and '%MOMM*%' not in text:
        raise FabError('missing Gerber units')
    apertures = {}
    for number, kind, values in re.findall(r'%ADD(\d+)(\w+),([^*]+)\*%', text):
        apertures[number] = (kind, [float(value) for value in values.split('X')])
    strokes, shapes, polygons = Counter(), [], []
    region = None
    position = (0, 0)
    tool = None
    dark = True
    body = re.sub(r'%[^%]*%', lambda match: match[0][1:-1] if match[0].startswith('%LP') else '', text)
    for word in map(str.strip, body.split('*')):
        if word in ('LPD', 'LPC'):
            dark = word == 'LPD'
        elif word == 'G36':
            region = []
        elif word == 'G37':
            if not region:
                raise FabError('empty Gerber region')
            if dark:
                shapes.append(box(region))
                polygons.append(region)
            region = None
        elif re.fullmatch(r'D\d{2,}', word):
            tool = word[1:]
        elif not word.startswith('G04') and word.endswith(('D01', 'D02', 'D03')):
            coords = dict(re.findall(r'([XYIJ])([+-]?\d+)', word))
            previous = position
            position = (origin[0] + int(coords['X']) * scale / 10**int(fmt[4]) if 'X' in coords else previous[0],
                        origin[1] - int(coords['Y']) * scale / 10**int(fmt[6]) if 'Y' in coords else previous[1])
            if region is not None:
                region.append(position)
            elif dark and not word.endswith('D02'):
                if tool not in apertures:
                    raise FabError('undefined Gerber aperture')
                width, height = (size * scale for size in aperture(*apertures[tool]))
                if word.endswith('D03'):
                    shapes.append((*position, width, height))
                else:
                    ends = sorted(tuple(round(value, 4) for value in point) for point in (previous, position))
                    strokes[(*ends[0], *ends[1], round(width, 4))] += 1
    if region is not None or not (strokes or shapes):
        raise FabError('unfinished or empty plot')
    return strokes, shapes, polygons


def area(poly):
    return abs(sum(first[0]*last[1] - last[0]*first[1] for first, last in zip(poly, poly[1:] + poly[:1]))) / 2


def contains(poly, point):
    px, py = point
    inside = False
    for (ax, ay), (bx, by) in zip(poly, poly[1:] + poly[:1]):
        if (ay > py) != (by > py) and px < ax + (py-ay)*(bx-ax)/(by-ay):
            inside = not inside
    return inside


def includes(actual, required):
    extra = list((actual - required).elements())
    for item in (required - actual).elements():
        match = next((index for index, other in enumerate(extra) if near(item, other)), None)
        if match is None:
            return False
        extra.pop(match)
    return True


def compare_plot(actual, expected, kind, pads):
    strokes, shapes, polygons = actual
    lines, openings, zones = expected
    if not includes(strokes, lines) or (not kind.startswith('silk') and strokes.total() != lines.total()):
        raise FabError(f'{kind}: missing, extra or misplaced strokes')
    if kind.startswith('copper'):
        fills = [poly for poly in polygons if area(poly) > 5]
        reference = [poly for poly in zones if area(poly) > 5]
        if not fills or not math.isclose(sum(map(area, fills)), sum(map(area, reference)), rel_tol=FILL_TOL):
            raise FabError(f'{kind}: zone fill differs from board')
        if kind == 'copper_bottom':
            ground = next(pad for pad in pads if pad['number'] == '8')
            px, py = ground['x'], ground['y']
            samples = [(px + dx, py + dy) for dx, dy in ((0, 0), (0.65, 0), (-0.65, 0), (0, 0.15), (0, -0.15))]
            if not any(contains(poly, point) for poly in fills for point in samples):
                raise FabError('no plotted ground fill at U4 ground pad')
            for pad in pads:
                if pad['net'] != ground['net'] and any(contains(poly, (pad['x'], pad['y'])) for poly in fills):
                    raise FabError(f"plotted fill overlaps U4.{pad['number']}")
        shapes = [shape for shape in shapes if max(shape[2:]) < 3]
        openings = [shape for shape in openings if max(shape[2:]) < 3]
    if not includes(Counter(shapes), Counter(openings)) or (not kind.startswith('silk') and len(shapes) != len(openings)):
        raise FabError(f'{kind}: missing, extra, resized or misplaced plotted features')


def excellon(text):
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if not lines or lines[0] != 'M48' or lines[-1] != 'M30':
        raise FabError('incomplete Excellon drill')
    units = re.search(r'^(INCH|METRIC)(.*)$', text, re.M)
    if not units:
        raise FabError('missing Excellon units')
    scale = 25.4 if units[1] == 'INCH' else 1.0
    fmt = re.search(r'FORMAT=\{(\d):(\d)', text)
    whole, places = map(int, fmt.groups()) if fmt else ((2, 4) if scale > 1 else (3, 3))

    def number(raw):
        if '.' in raw or 'decimal' in text or (not fmt and ',' not in units[2]):
            return float(raw) * scale
        if 'LZ' in units[2]:
            raw = raw.ljust(whole + places + int(raw.startswith(('-', '+'))), '0')
        return int(raw) * scale / 10**places

    def point(raw):
        match = re.fullmatch(r'X([+\-\d.]+)Y([+\-\d.]+)', raw)
        if not match:
            raise FabError('invalid Excellon location')
        return number(match[1]), -number(match[2])

    tools = {}
    plated = tool = start = file_plating = None
    hits = []
    for line in lines:
        role = re.search(r'(?:FileFunction|AperFunction),(NonPlated|Plated),', line)
        if role:
            plated = role[1] == 'Plated'
            if 'FileFunction' in line:
                file_plating = plated
            if file_plating is not None and file_plating != plated:
                raise FabError('conflicting Excellon plating')
        if line.startswith('T'):
            tool, _, diameter = line.partition('C')
            if diameter:
                tools[tool] = float(diameter) * scale, plated
        elif line.startswith('G00'):
            start = point(line[3:])
        elif line.startswith('G01') and start is not None:
            hits.append((start, point(line[3:]), *tools[tool]))
            start = None
        elif line.startswith(('X', 'Y')):
            first, _, last = line.partition('G85')
            hits.append((point(first), point(last or first), *tools[tool]))
        elif line.startswith('G91'):
            raise FabError('incremental drilling not supported')
    if start is not None or not hits:
        raise FabError('empty or unfinished drill')
    return hits


def board_drills(probe, origin):
    for hole in probe['holes'] + probe['vias']:
        px, py = hole['x'] - origin[0], hole['y'] - origin[1]
        width, height = hole['drill'], hole.get('drill_y', hole['drill'])
        angle = math.radians(hole.get('rot', 0) + (90 if height > width else 0))
        radius = abs(width-height)/2
        dx, dy = radius*math.cos(angle), -radius*math.sin(angle)
        yield (px-dx, py-dy), (px+dx, py+dy), min(width, height), hole.get('plated', True)


def drill_matches(hits, expected):
    left = list(expected)
    for first, last, diameter, plated in hits:
        for index, (start, end, width, plating) in enumerate(left):
            if (abs(diameter-width) <= TOL and plated in (None, plating)
                    and ((near(first, start) and near(last, end)) or (near(first, end) and near(last, start)))):
                left.pop(index)
                break
        else:
            return False
    return not left
