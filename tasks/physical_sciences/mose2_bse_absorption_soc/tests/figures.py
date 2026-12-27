"""Find table curves in raster plots, allowing affine axes, overlays, and panel layouts."""

import numpy as np
from PIL import Image, ImageFilter


def panels(image):
    rgba = image.convert('RGBA')
    rgba.thumbnail((640, 420))
    canvas = Image.new('RGBA', rgba.size, 'white')
    canvas.alpha_composite(rgba)
    rgb = np.asarray(canvas.convert('RGB')).astype(float)
    background = np.median(rgb.reshape(-1, 3), axis=0)
    contrast = np.abs(rgb - background).max(axis=2)
    ink = contrast > max(12, min(48, contrast.max() * .24))
    if min(ink.shape) < 40 or ink.mean() > .55:
        return
    spans = {}
    for idx, row in enumerate(ink):
        breaks = np.flatnonzero(np.diff(np.r_[False, row, False]))
        for left, right in breaks.reshape(-1, 2):
            if right - left >= ink.shape[1] * .20:
                spans.setdefault((left // 5, right // 5), []).append((left, right, idx))
    boxes = []
    for lines in spans.values():
        left, right, top = lines[0]
        bottom = lines[-1][2]
        if bottom - top >= ink.shape[0] * .30:
            boxes.append((top, bottom, left, right))
        elif top > ink.shape[0] * .65 and right-left > ink.shape[1] * .5:
            boxes.append((0, top, left, right))
    boxes.append((0, ink.shape[0], 0, ink.shape[1]))
    for top, bottom, left, right in boxes[:8]:
        mask = ink[top:bottom, left:right].copy()
        mask[:, mask.mean(axis=0) > .80] = False
        mask[mask.mean(axis=1) > .85] = False
        color = rgb[top:bottom, left:right]
        colored = mask & (np.ptp(color, axis=2) > 27)
        if colored.any():
            columns = np.flatnonzero(colored.any(axis=0))
            groups = np.split(columns, np.flatnonzero(np.diff(columns) > .035*mask.shape[1])+1)
            if len(groups) > 1:
                for group in groups:
                    if len(group) > .2*mask.shape[1]:
                        yield colored[:, group[0]:group[-1]+1]
            yield colored
        yield mask


def nearby(mask):
    return np.asarray(Image.fromarray(mask.astype('uint8')).filter(ImageFilter.MaxFilter(5)))


def band_match(image, blocks):
    axis = np.array(blocks[0])[:, 0]
    fractions = np.linspace(.02, .98, 40)
    traces = np.array([np.interp(axis[0] + fractions * np.ptp(axis), axis, np.array(block)[:, 1])
                       for block in blocks[45:47]])
    traces -= traces[0].max()
    gap = traces[1].min()
    if gap <= 0:
        return 0.
    traces /= gap
    best = 0.
    for mask in panels(image):
        height, width = mask.shape
        columns = np.flatnonzero(mask.sum(axis=0) >= 2)
        if len(columns) < width * .45:
            continue
        field = nearby(mask)
        origins, scales = np.meshgrid(np.arange(10, height, 2), np.arange(10, int(height * .65), 2))
        valid = origins > scales
        origins, scales = origins[valid], scales[valid]
        for left, right in [(0, width-1), (.045*width, .955*width), (columns[0], columns[-1])]:
            horizontal = np.rint(left + fractions * (right-left)).astype(int)
            blank = 1 - field[(origins-scales//2)[:, None], horizontal].mean(axis=1)
            selected = np.flatnonzero(blank > .70)
            for trace in traces:
                vertical = np.rint(origins[selected, None] - scales[selected, None]*trace).astype(int)
                visible = (vertical >= 0) & (vertical < height)
                hits = field[vertical.clip(0, height-1), horizontal] * visible
                support = hits.sum(axis=1) / np.maximum(25, visible.sum(axis=1))
                blank[selected] = np.minimum(blank[selected], support)
                selected = selected[blank[selected] > best]
            if selected.size:
                best = max(best, float(blank[selected].max()))
            if best >= .85:
                return best
    return best


def spectrum_match(image, spectrum, first, second):
    omega, signal = np.array(spectrum).T
    peaks = np.flatnonzero((signal[1:-1] >= signal[:-2]) & (signal[1:-1] > signal[2:])) + 1
    peaks = peaks[(omega[peaks] >= first) & (omega[peaks] <= first + 1.4)]
    pair = np.searchsorted(omega, [first, second])
    anchors = np.unique(np.r_[pair, peaks[signal[peaks].argsort()[-3:]]])
    anchors = anchors[signal[anchors] > 0]
    samples = np.linspace(max(omega[0], first-.10), min(omega[-1], first+1.4), 241)
    values = np.interp(samples, omega, signal)
    best = 0.
    for mask in panels(image):
        height, width = mask.shape
        baseline_rows = np.arange(height//2, height)
        baseline = baseline_rows[mask[baseline_rows].sum(axis=1).argmax()]
        field = nearby(mask)
        envelope = np.where(mask.any(axis=0), mask.argmax(axis=0), height)
        tips = np.flatnonzero((envelope[1:-1] < envelope[:-2]) & (envelope[1:-1] <= envelope[2:])) + 1
        tips = tips[envelope[tips] < height-10]
        if len(tips) < 2:
            continue
        left, right = np.triu_indices(len(tips), 1)
        left, right = tips[left], tips[right]
        for idx, anchor in enumerate(anchors):
            for other in anchors[idx+1:]:
                scale = (right-left) / (omega[other]-omega[anchor])
                start = left + (first-omega[anchor])*scale
                end = start + (second-first)*scale
                fits = (end-start >= 5) & (start >= 0) & (end < width)
                for zero in (baseline, height-1, int(.955*height)):
                    amplitude = (zero-envelope[left]) / signal[anchor]
                    aligned = fits & (amplitude*signal[anchor] > 8) & (
                        abs(zero-amplitude*signal[other]-envelope[right]) < .05*height)
                    aligned &= amplitude * signal[anchors].max() >= .20 * height
                    for pos, peak in zip((start, end), pair):
                        row = np.rint(zero - amplitude*signal[peak]).astype(int)
                        col = np.rint(pos).astype(int).clip(0, width-1)
                        aligned &= (row >= 0) & (field[row.clip(0, height-1), col] > 0)
                    candidates = np.flatnonzero(aligned)
                    for offset in range(0, len(candidates), 256):
                        group = candidates[offset:offset+256]
                        horizontal = np.rint(start[group, None] + scale[group, None]*(samples-first)).astype(int)
                        vertical = np.rint(zero-amplitude[group, None]*values).astype(int)
                        active = (horizontal >= 0) & (horizontal < width) & (vertical < zero-5)
                        hits = field[vertical.clip(0, height-1), horizontal.clip(0, width-1)]
                        hits = hits * active * (vertical >= 0)
                        score = hits.sum(axis=1) / np.maximum(14, active.sum(axis=1))
                        best = max(best, float(score.max()))
                    if best >= .88:
                        return best
    return best
