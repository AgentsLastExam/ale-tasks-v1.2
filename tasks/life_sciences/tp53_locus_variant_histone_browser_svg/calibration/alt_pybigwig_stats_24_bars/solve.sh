#!/usr/bin/env bash
# Live alternative route at coarse resolution: pyBigWig stats(nBins=24) (zoom-level means of
# the 0-based window) as 24 rect bars, full base-pair ruler; a legal view at twice the
# instruction's minimum of 12 bars.
set -euo pipefail
base=/media/user/data/agenthle/life_sciences/tp53_locus_variant_histone_browser_svg/base
python - "$base" <<'PY'
import sys, pyBigWig
base = sys.argv[1]
bw = pyBigWig.open(f"{base}/input/wgEncodeBroadHistoneK562H3k27acStdSig.bigWig")
means = [v or 0.0 for v in bw.stats("chr17", 7571650, 7590910, nBins=24)]
vmax = max(means)
out = ['<svg xmlns="http://www.w3.org/2000/svg" width="1500" height="400">',
       '<text x="50" y="25">Genome browser view hg19 chr17:7,571,651-7,590,910 (TP53)</text>']
for t in (7571651, 7575000, 7580000, 7585000, 7590910):
    out.append(f'<text x="{50 + (t - 7571650) / 19260 * 1400:.1f}" y="50" font-size="10">{t:,}</text>')
out += ['<text x="50" y="80">K562 structural variants (VCF): none</text>', '<text x="50" y="130">K562 H3K27ac BigWig, 24-bin means</text>']
for i, v in enumerate(means):
    h = v / vmax * 200
    out.append(f'<rect x="{50 + i * 1400 / 24:.3f}" y="{380 - h:.3f}" width="{1400 / 24:.3f}" height="{h:.3f}" fill="teal" stroke="none"/>')
out.append('</svg>')
open(f"{base}/output/output.svg", "w").write("\n".join(out) + "\n")
PY
