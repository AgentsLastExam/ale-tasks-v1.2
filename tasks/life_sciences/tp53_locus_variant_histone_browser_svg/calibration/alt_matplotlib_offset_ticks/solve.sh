#!/usr/bin/env bash
# Live alternative route: pyBigWig intervals plotted with Matplotlib 3.11 (svg.fonttype 'none',
# as the instruction's <text> sentence leads to), default tick formatter: ticks 7.5725 ... with a
# "1e6" multiplier label, and the exact locus in the title.
set -euo pipefail
base=/media/user/data/agenthle/life_sciences/tp53_locus_variant_histone_browser_svg/base
python - "$base" <<'PY'
import sys, pyBigWig, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
base = sys.argv[1]
bw = pyBigWig.open(f"{base}/input/wgEncodeBroadHistoneK562H3k27acStdSig.bigWig")
xs, ys = [], []
for a, b, v in bw.intervals("chr17", 7571650, 7590910):
    if xs and xs[-1] < a:
        xs += [xs[-1], a]; ys += [0, 0]
    xs += [max(a, 7571650), min(b, 7590910)]; ys += [v, v]
plt.rcParams["svg.fonttype"] = "none"
plt.rcParams["path.simplify"] = False
fig, (lane, track) = plt.subplots(2, 1, figsize=(14, 4.5), sharex=True, gridspec_kw={"height_ratios": [1, 3]})
lane.set_yticks([]); lane.set_ylabel("K562 SVs (VCF)")
lane.text(0.01, 0.5, "no structural-variant records in this window", transform=lane.transAxes, va="center")
track.plot(xs, ys, color="#1f5fa8", linewidth=0.8)
track.set_xlim(7571650, 7590910); track.set_ylim(0, None); track.set_ylabel("K562 H3K27ac (BigWig)")
track.set_xlabel("chr17 position")
fig.suptitle("TP53 chr17:7,571,651-7,590,910 (hg19)")
fig.savefig(f"{base}/output/output.svg")
PY
