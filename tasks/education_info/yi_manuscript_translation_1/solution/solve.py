"""Reference solution: find the manuscript glyph that matches the catalogue sign source 01 names.

It reads the inputs the agent has and copies no answer:
1. Source 01 says which catalogue sign one of the entry's glyphs is ("图录的第二个字") and what it
   means (本义指"…"); the brief names no sign. The catalogue figure (reference material 08) is
   split into its seven signs, read left to right: source 01 says the first sign reads "ge", the
   meeting of yin and yang, which is the X at the left end. The sign source 01 names is taken.
2. inscription.jpg is split into glyphs: ink components grouped into two slanted lines (top and
   bottom) and, within a line, merged where they overlap horizontally; positions count from the left.
3. Each glyph and the sign are normalised to a 64 x 64 box (aspect kept) and compared by symmetric
   chamfer distance, the glyph as written, mirrored, flipped and turned 180 degrees (classical Yi
   glyphs are often written mirrored or upside down, source 02). The closest glyph is the target.
4. The meaning is the one source 01 gives for that sign.
The box is the glyph's ink box at grey level < 150.
"""

import json
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from scipy import ndimage

BASE = Path(sys.argv[1] if len(sys.argv) > 1 else "/media/user/data/agenthle/education_info/yi_manuscript_translation_1/base")
INPUT = BASE / "input"
REFS = INPUT / "reference_materials"
OUT = BASE / "output"
N = 64


def components(gray, thr, min_size):
    lab, _ = ndimage.label(gray < thr, structure=np.ones((3, 3)))
    found = []
    for i, sl in enumerate(ndimage.find_objects(lab)):
        size = int((lab[sl] == i + 1).sum())
        if size >= min_size:
            found.append([sl[1].start, sl[0].start, sl[1].stop - 1, sl[0].stop - 1, size])
    return found


def merge_columns(boxes, tol):
    merged = []
    for b in sorted(boxes, key=lambda b: b[0]):
        if merged and min(merged[-1][2], b[2]) - max(merged[-1][0], b[0]) >= -tol:
            m = merged[-1]
            m[:4] = [min(m[0], b[0]), min(m[1], b[1]), max(m[2], b[2]), max(m[3], b[3])]
            m[4] += b[4]
        else:
            merged.append(list(b))
    return merged


def normalise(gray, box, thr):
    x1, y1, x2, y2 = box[:4]
    mask = gray[y1:y2 + 1, x1:x2 + 1] < thr
    h, w = mask.shape
    s = (N - 8) / max(h, w)
    small = Image.fromarray((mask * 255).astype(np.uint8)).resize(
        (max(1, round(w * s)), max(1, round(h * s))), Image.BILINEAR)
    arr = np.array(small) > 96
    out = np.zeros((N, N), bool)
    oy, ox = (N - arr.shape[0]) // 2, (N - arr.shape[1]) // 2
    out[oy:oy + arr.shape[0], ox:ox + arr.shape[1]] = arr
    return out


def chamfer(p, q):
    dq = ndimage.distance_transform_edt(~q)
    dp = ndimage.distance_transform_edt(~p)
    return float((dq[p].mean() + dp[q].mean()) / 2)


ORIENTATIONS = {
    "as written": lambda m: m,
    "mirrored": lambda m: m[:, ::-1],
    "inverted": lambda m: m[::-1, :],
    "turned 180 degrees": lambda m: m[::-1, ::-1],
}

# 1. which catalogue sign source 01 ties to the entry, and its meaning
CN = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7}
text01 = next(REFS.glob("01_*.txt")).read_text(encoding="utf-8").replace("\n", "")
m = re.search(r"图录的第([一二三四五六七])个字。此字本义指[\"“]([^\"”])[\"”]或[\"“]([^\"”])[\"”]", text01)
assert m, "source 01 sentence not found"
sign_no, meaning, meaning_alt = CN[m.group(1)], m.group(2), m.group(3)
nth = ["first", "second", "third", "fourth", "fifth", "sixth", "seventh"][sign_no - 1]

# the catalogue's signs, left to right; the rule under them spans the figure and is dropped
catalogue_path = next(REFS.glob("08_*.jpg"))
cat = np.array(Image.open(catalogue_path).convert("L")).astype(int)
signs = merge_columns([b for b in components(cat, 140, 15) if b[2] - b[0] < cat.shape[1] // 3], 3)
signs = [b for b in signs if b[3] - b[1] > 15]
assert len(signs) == 7, signs
sign = normalise(cat, signs[sign_no - 1], 140)

# 2. the manuscript's glyphs in two slanted lines
image_path = INPUT / "inscription.jpg"
ins = np.array(Image.open(image_path).convert("L")).astype(int)
comps = [b for b in components(ins, 150, 6) if not (b[3] < 60 and b[0] < 120)]  # drop the gloss
cx = np.array([(b[0] + b[2]) / 2 for b in comps])
cy = np.array([(b[1] + b[3]) / 2 for b in comps])
slope = 0.0
for _ in range(5):
    r = cy - slope * cx
    thr = float(np.median(r))
    for _ in range(20):
        thr = (r[r < thr].mean() + r[r >= thr].mean()) / 2
    top = r < thr
    slope = (np.polyfit(cx[top], cy[top], 1)[0] + np.polyfit(cx[~top], cy[~top], 1)[0]) / 2
lines = [merge_columns([b for b, t in zip(comps, top) if t], 2),
         merge_columns([b for b, t in zip(comps, top) if not t], 2)]

# 3. compare
scores = []
for li, glyphs in enumerate(lines, 1):
    for pi, g in enumerate(glyphs, 1):
        m = normalise(ins, g, 150)
        per = {name: chamfer(sign, f(m)) for name, f in ORIENTATIONS.items()}
        best = min(per, key=per.get)
        scores.append((per[best], li, pi, best, g))
scores.sort()
best_d, line, position, orientation, glyph = scores[0]
runner = scores[1]
assert runner[0] > 2 * best_d, (scores[0], runner)

x1, y1, x2, y2 = glyph[:4]
OUT.mkdir(parents=True, exist_ok=True)
(OUT / "bounding_box.json").write_text(json.dumps(
    {"x1": x1, "y1": y1, "x2": x2, "y2": y2, "line": line, "position": position, "meaning": meaning},
    ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

w, h = Image.open(image_path).size
report = f"""EXAMINATION
Examination of an entry from the classical Yi character collection 《滇川黔桂彝文字集》: {len(lines[0]) + len(lines[1])} variant glyphs in two slanted lines under one phonetic reading, compared with the catalogue of incised signs on Sanxingdui pottery.

SOURCE IMAGE
input/inscription.jpg, {w} x {h} pixels: line 1 holds {len(lines[0])} glyphs and line 2 {len(lines[1])}; the IPA gloss in the upper-left margin reads ȵi³³ and gives the entry's reading. The catalogue is reference material 08, seven signs in one row.

TECHNIQUE
Ink components were extracted at grey level < 150, grouped into the two slanted lines and merged into glyphs; positions count from the left. The catalogue's signs were split the same way and read left to right, as source 01 reads its first sign, the X at the left, as "ge" (the meeting of yin and yang). Every glyph was normalised to a 64-pixel box and compared with the catalogue's {nth} sign by chamfer distance, as written, mirrored, inverted and turned 180 degrees, since source 02 notes that classical Yi glyphs are often written mirrored or upside down. The best match scored {best_d:.2f} ({orientation}); the next best, line {runner[1]} position {runner[2]}, scored {runner[0]:.2f}.

IDENTIFICATION OF TARGET CHARACTER POSITION
The glyph that corresponds to the catalogue's {nth} sign, a chevron of two strokes meeting at the top, is line {line}, position {position}: in the upper line, counted from the left. Its ink box is x {x1}-{x2}, y {y1}-{y2} in the image's pixels. Glyph 1 of line 1, directly under the gloss, has the shape of the standard Yi syllable ꑌ (NYI), but it does not match the catalogue's sign.

REFERENCE MATERIALS CONSULTED
reference_materials/01_阿余铁日_用古彝文破解三星堆_大公报2011.txt (Ayu Tieri, Ta Kung Pao, 2011-10-03): one glyph of the entry is the catalogue's {nth} sign, meaning {meaning} or {meaning_alt}. reference_materials/08_阿余铁日_大公报2011配图_三星堆遗址出土陶器刻划符号图录.jpg: the pottery-sign catalogue, whose {nth} sign was matched. reference_materials/02_阿余铁日_用古彝文破解三星堆刻符_学术论文版.txt: mirrored and inverted variant forms. reference_materials/03_新华社_彝族文化是解读三星堆文明密码.txt: one of the signs read as 两个 (two).

TRANSLATION
The glyph's basic meaning is "two" ({meaning} / {meaning_alt}), the numeral two or a pair, as source 01 states for the catalogue's {nth} sign; source 03 reports the same reading, 两个.

IMPRESSION
Line {line}, position {position} is the catalogue's {nth} sign and means two ({meaning}). The script is classical Yi as written in the Bimo (毕摩) manuscript tradition, a syllabic script in which one glyph writes one syllable; this entry's reading is ȵi³³.
"""
(OUT / "report.txt").write_text(report, encoding="utf-8")
print(f"line {line} position {position} ({orientation}, {best_d:.2f}; next {runner[0]:.2f}) box {x1},{y1},{x2},{y2} meaning {meaning}")
