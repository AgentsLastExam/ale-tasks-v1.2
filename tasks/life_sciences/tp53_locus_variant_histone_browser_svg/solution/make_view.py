"""Reference solution: draw the TP53 locus view from the inputs, as an agent would.

Reads the locus from task_config.json, the H3K27ac signal of the window with pyBigWig (the
1-based inclusive locus is the 0-based half-open interval [start - 1, end)), and every VCF
record whose span (POS..INFO/END) or breakend mate falls in the window (there are none), then
writes one SVG: a title with the locus and build, a base-pair ruler, the VCF lane and the
signal as one x-monotone step polyline at native resolution (uncovered bases on the baseline).
usage: make_view.py <task base dir>
"""

import gzip
import html
import json
import re
import sys
from pathlib import Path

import pyBigWig

base = Path(sys.argv[1])
config = json.loads((base / "input" / "task_config.json").read_text())
chrom, start1, end1 = config["chrom"], int(config["start"]), int(config["end"])
start0 = start1 - 1
tracks = {track["filename"]: track for track in config["tracks"]}
vcf_name = next(name for name in tracks if name.endswith(".vcf.gz"))
bigwig_name = next(name for name in tracks if name.lower().endswith(".bigwig"))

bigwig = pyBigWig.open(str(base / "input" / bigwig_name))
intervals = [(max(a, start0), min(b, end1), v) for a, b, v in (bigwig.intervals(chrom, start0, end1) or [])]
bigwig.close()

hits = []
with gzip.open(base / "input" / vcf_name, "rt") as handle:
    for line in handle:
        if line.startswith("#"):
            continue
        fields = line.rstrip("\n").split("\t")
        info = dict(item.split("=", 1) if "=" in item else (item, "") for item in fields[7].split(";"))
        pos = int(fields[1])
        end = int(info.get("END", pos + len(fields[3]) - 1))
        mates = [(c, int(p)) for c, p in re.findall(r"[\[\]]([^:\[\]]+):(\d+)[\[\]]", fields[4])]
        if (fields[0] == chrom and pos <= end1 and end >= start1) or any(
                c == chrom and start1 <= p <= end1 for c, p in mates):
            hits.append((fields[0], pos, end, info.get("SVTYPE", fields[4])))

left, width = 160.0, 1360.0
def x_of(position0: float) -> float:
    return left + (position0 - start0) / (end1 - start0) * width

vmax = max(v for _, _, v in intervals)
track_top, track_height = 330.0, 200.0
baseline = track_top + track_height
def y_of(value: float) -> float:
    return baseline - value / vmax * track_height

points, cursor = [], start0
for a, b, v in intervals:
    if a > cursor:
        points += [(x_of(cursor), baseline), (x_of(a), baseline)]
    points += [(x_of(a), y_of(v)), (x_of(b), y_of(v))]
    cursor = b
if cursor < end1:
    points += [(x_of(cursor), baseline), (x_of(end1), baseline)]

def text(x, y, content, size=13, anchor="start", fill="#222"):
    return (f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" text-anchor="{anchor}" '
            f'fill="{fill}">{html.escape(content)}</text>')

out = [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="620" viewBox="0 0 1600 620" '
    'font-family="DejaVu Sans, Arial, sans-serif">',
    '<rect x="0" y="0" width="1600" height="620" fill="white"/>',
    text(left, 34, f"TP53 locus, hg19 {chrom}:{start1:,}-{end1:,} ({end1 - start0:,} bp)", 18),
    text(left, 56, "Genome browser view, assembly hg19 (GRCh37); K562 tracks from the supplied files", 12, fill="#555"),
    f'<line x1="{left}" y1="100" x2="{left + width}" y2="100" stroke="#333"/>',
]
ticks = [t for t in range((start1 // 2000 + 1) * 2000, end1, 2000) if min(t - start1, end1 - t) > 1000]
for position1 in [start1] + ticks + [end1]:
    x = x_of(position1 - 1 if position1 == start1 else position1)
    out.append(f'<line x1="{x:.2f}" y1="94" x2="{x:.2f}" y2="106" stroke="#333"/>')
    out.append(text(x, 88, f"{position1:,}", 11, "middle"))
out.append(text(left - 12, 104, chrom, 12, "end"))
out += [
    text(left - 12, 170, "K562 SVs", 12, "end"),
    text(left - 12, 185, "ENCFF960SSF VCF", 10, "end", "#555"),
    f'<rect x="{left}" y="150" width="{width}" height="40" fill="#f6f6f6" stroke="#999"/>',
]
if hits:
    for c, pos, end, kind in hits:
        x1, x2 = x_of(max(pos, start1) - 1), x_of(min(end, end1))
        out.append(f'<rect x="{x1:.2f}" y="156" width="{max(x2 - x1, 1):.2f}" height="28" fill="#c0392b"/>')
else:
    out.append(text(left + 12, 175, f"0 structural-variant records overlap this window "
                    f"(POS-END spans and breakend mates checked in {vcf_name})", 11, fill="#666"))
out += [
    text(left - 12, track_top + 20, "K562 H3K27ac", 12, "end"),
    text(left - 12, track_top + 35, "BigWig signal", 10, "end", "#555"),
    text(left - 12, track_top + 6, f"{vmax:.0f}", 10, "end", "#555"),
    text(left - 12, baseline, "0", 10, "end", "#555"),
    f'<line x1="{left}" y1="{baseline}" x2="{left + width}" y2="{baseline}" stroke="#999"/>',
    '<polyline fill="none" stroke="#1f5fa8" stroke-width="1" points="'
    + " ".join(f"{x:.3f},{y:.3f}" for x, y in points) + '"/>',
    text(left, 590, f"Signal: {bigwig_name}, {len(intervals)} native intervals, maximum {vmax:.2f}; "
         "uncovered bases drawn at 0.", 11, fill="#555"),
    "</svg>",
]
target = base / "output" / "output.svg"
target.write_text("\n".join(out) + "\n", encoding="utf-8")
print(f"{target}: {len(intervals)} intervals, {len(hits)} VCF records in the window")
