#!/usr/bin/env bash
# Live route that breaks the stated serialization: Matplotlib ax.bar writes each bar as its own
# closed <path>, so the signal is split across 440 disconnected paths rather than drawn as one
# contour or as <rect> bars; labels are SVG text.
set -euo pipefail
base=/media/user/data/agenthle/life_sciences/tp53_locus_variant_histone_browser_svg/base
python - "$base" <<'PY'
import sys, pyBigWig, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
base = sys.argv[1]
bw = pyBigWig.open(f"{base}/input/wgEncodeBroadHistoneK562H3k27acStdSig.bigWig")
iv = [(max(a, 7571650), min(b, 7590910), v) for a, b, v in bw.intervals("chr17", 7571650, 7590910)]
plt.rcParams["svg.fonttype"] = "none"
fig, (lane, track) = plt.subplots(2, 1, figsize=(14, 4.5), sharex=True, gridspec_kw={"height_ratios": [1, 3]})
lane.set_yticks([]); lane.set_ylabel("K562 SVs (VCF)")
track.bar([a for a, _, _ in iv], [v for *_, v in iv], width=[b - a for a, b, _ in iv], align="edge", color="#1f5fa8", linewidth=0)
track.set_xlim(7571650, 7590910); track.set_ylabel("K562 H3K27ac (BigWig)")
track.xaxis.set_major_formatter(lambda v, p: f"{int(v):,}")
fig.suptitle("TP53 chr17:7,571,651-7,590,910 (hg19)")
fig.savefig(f"{base}/output/output.svg")
PY
