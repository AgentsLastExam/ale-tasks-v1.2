"""Difference masks for labels, signal and lane marks in the final paint order."""

import io
import math
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

from PIL import Image, ImageChops

RASTER = Path(__file__).with_name('raster.py')


def contrast(first, second, threshold=12):
    red, green, blue = ImageChops.difference(first, second).split()
    return ImageChops.lighter(red, ImageChops.lighter(green, blue)).point(lambda level: 255 if level >= threshold else 0)


class Paint:
    def __init__(self, root, viewport):
        self.left, self.top, width, height = viewport
        self.width = width if math.isfinite(width) else 2400
        self.height = height if math.isfinite(height) else 1600
        self.scale = min(2, 3000 / max(self.width, self.height))
        self.size = (max(1, round(self.width * self.scale)), max(1, round(self.height * self.scale)))
        self.root = root
        self.text = {elem for elem in root.iter() if elem.tag.split('}')[-1] == 'text'}
        self.lines = {elem for elem in root.iter() if elem.tag.split('}')[-1] == 'line'}
        self.line_mask = None
        self.full = self.render(set())
        self.plain = self.render(self.text) if self.text else self.full
        self.letters = contrast(self.full, self.plain)
        shapes = {elem for elem in root.iter() if elem.tag.split('}')[-1] in {
            'rect', 'circle', 'ellipse', 'polygon', 'polyline', 'line', 'path', 'image', 'use'}}
        self.ink = self.render(shapes, alpha=True) if self.text else self.letters

    def render(self, omit, alpha=False):
        def copy(elem, depth=0):
            while depth >= 12 and elem.tag.split('}')[-1] == 'g' and not elem.attrib and len(elem) == 1:
                elem = elem[0]
            tag = elem.tag.split('}')[-1]
            if elem in omit or tag in {'script', 'foreignObject', 'metadata', 'feImage'}:
                return None
            attrs = {key: value for key, value in elem.attrib.items()
                     if key.split('}')[-1] not in {'href', 'base'} or value.startswith('#')}
            if tag == 'image':
                return ET.Element(elem.tag.replace('image', 'rect'), dict(attrs, fill='gray'))
            result = ET.Element(elem.tag, attrs)
            result.text, result.tail = elem.text, elem.tail
            for child in elem:
                drawn = copy(child, depth + 1)
                if drawn is not None:
                    result.append(drawn)
            return result

        view = copy(self.root)
        view.set('viewBox', f'{self.left} {self.top} {self.width} {self.height}')
        view.set('width', str(self.size[0]))
        view.set('height', str(self.size[1]))
        view.set('style', view.get('style', '') + f';width:{self.size[0]}px!important;height:{self.size[1]}px!important')
        command = ['/usr/bin/python3', '-IB', str(RASTER), *map(str, self.size)]
        rendered = subprocess.run(command, input=ET.tostring(view), stdout=subprocess.PIPE,
                                  stderr=subprocess.DEVNULL, timeout=60)
        if rendered.returncode == 2:
            raise ValueError('SVG cannot be rendered')
        rendered.check_returncode()
        image = Image.open(io.BytesIO(rendered.stdout)).convert('RGBA')
        if alpha:
            return image.getchannel('A').point(lambda level: 255 if level >= 60 else 0)
        return Image.alpha_composite(Image.new('RGBA', image.size, 'white'), image).convert('RGB')

    def point(self, xpos, ypos):
        return round((xpos - self.left) * self.scale), round((ypos - self.top) * self.scale)

    def box(self, left, top, right, bottom):
        start, upper = self.point(left, top)
        end, lower = self.point(right, bottom)
        return (max(0, start), max(0, upper), min(self.size[0], end + 1), min(self.size[1], lower + 1))

    def readable(self, bounds):
        left, top, right, bottom = bounds
        start, upper, end, lower = box = self.box(*bounds)
        if end <= start or lower <= upper:
            return False
        if (end - start) * (lower - upper) < 0.72 * (right - left) * (bottom - top) * self.scale**2:
            return False
        visible = self.letters.crop(box).histogram()[255]
        return visible >= max(3, 0.72 * self.ink.crop(box).histogram()[255])

    def mask(self, shapes, threshold=12):
        return contrast(self.full, self.render(shapes), threshold)

    def marked(self, xpos, top, bottom):
        if self.line_mask is None:
            self.line_mask = self.mask(self.lines)
        left, upper, right, lower = box = self.box(xpos - 1, top, xpos + 1, bottom)
        return right > left and lower > upper and self.line_mask.crop(box).getbbox() is not None

    def signal_visible(self, mask, samples):
        hits = []
        peak = max((height for _, _, height in samples), default=0)
        for xpos, ypos, height in samples:
            column, row = self.point(xpos, ypos)
            radius = max(2, round(min(5, 0.02 * height) * self.scale))
            if -radius <= column < self.size[0] + radius and -radius <= row < self.size[1] + radius:
                hit = mask.crop((column-2, row-radius, column+3, row+radius+1)).getbbox()
            else:
                hit = None
            hits.append((height, bool(hit)))
        high = [hit for height, hit in hits if height >= 0.8 * peak]
        # An axis stroke can legitimately obscure subpixel signal. Weight by
        # projected height within the four-pixel probe, capping the influence
        # of tall peaks so they cannot compensate for a missing signal body.
        body = [(min(4, h * self.scale), hit) for h, hit in hits if h * self.scale >= 0.3]
        return (any(hit for height, hit in hits if height >= 0.99 * peak)
                and sum(high) >= 0.9 * len(high)
                and sum(w for w, hit in body if hit) >= 0.85 * sum(w for w, _ in body))
