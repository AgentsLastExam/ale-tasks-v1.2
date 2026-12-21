#!/usr/bin/env bash
# Live alternative route: pyBigWig intervals as one Matplotlib stairs() step path (uncovered
# runs at 0; svg.fonttype 'none'), tick labels as bare megabase numbers ("7.575") with the unit
# in the axis label ("(Mb)").
set -euo pipefail
base=/media/user/data/agenthle/life_sciences/tp53_locus_variant_histone_browser_svg/base
python - "$base" <<'PY'
import sys, pyBigWig, matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import FuncFormatter
base = sys.argv[1]
bw = pyBigWig.open(f"{base}/input/wgEncodeBroadHistoneK562H3k27acStdSig.bigWig")
edges, values = [7571650], []
for a, b, v in bw.intervals("chr17", 7571650, 7590910):
    a, b = max(a, 7571650), min(b, 7590910)
    if a > edges[-1]:
        values.append(0.0); edges.append(a)
    values.append(v); edges.append(b)
if edges[-1] < 7590910:
    values.append(0.0); edges.append(7590910)
plt.rcParams["svg.fonttype"] = "none"
fig, (lane, track) = plt.subplots(2, 1, figsize=(14, 4.5), sharex=True, gridspec_kw={"height_ratios": [1, 3]})
lane.set_yticks([]); lane.set_ylabel("VCF")
lane.text(0.01, 0.5, "ENCFF960SSF: 0 variants", transform=lane.transAxes, va="center")
track.stairs(values, edges, color="#1f5fa8", linewidth=0.8)
track.set_xlim(7571650, 7590910); track.set_ylabel("H3K27ac")
track.xaxis.set_major_formatter(FuncFormatter(lambda v, p: f"{v / 1e6:.3f}"))
track.set_xlabel("chr17 position (Mb), hg19")
fig.suptitle("K562 TP53 locus chr17:7571651-7590910")
fig.savefig(f"{base}/output/output.svg")
PY
