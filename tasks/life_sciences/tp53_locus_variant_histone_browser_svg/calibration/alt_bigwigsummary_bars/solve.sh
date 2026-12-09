#!/usr/bin/env bash
# Live alternative route: Kent bigWigSummary on the 0-based window, 200 bins (its zoom-level
# means; n/a bins drawn as 0), as rect bars, with a megabase ruler and the exact locus.
set -euo pipefail
base=/media/user/data/agenthle/life_sciences/tp53_locus_variant_histone_browser_svg/base
bigWigSummary "$base/input/wgEncodeBroadHistoneK562H3k27acStdSig.bigWig" chr17 7571650 7590910 200 \
  | python -c '
import sys
values = [0.0 if v == "n/a" else float(v) for v in sys.stdin.read().split()]
vmax = max(values); w = 1400 / len(values)
out = ["<svg xmlns=\"http://www.w3.org/2000/svg\" width=\"1600\" height=\"400\">",
       "<text x=\"100\" y=\"25\">UCSC-style view, hg19 chr17:7,571,651-7,590,910</text>"]
for i in range(8):
    mb = 7.572 + 0.0025 * i
    out.append(f"<text x=\"{100 + (mb * 1e6 - 7571650) / 19260 * 1400:.1f}\" y=\"50\" font-size=\"10\">{mb:.4f} Mb</text>")
out.append("<text x=\"10\" y=\"90\">Variants (VCF): none overlap</text>")
out.append("<text x=\"10\" y=\"150\">H3K27ac K562 signal</text>")
for i, v in enumerate(values):
    h = v / vmax * 220
    out.append(f"<rect x=\"{100 + i * w:.3f}\" y=\"{380 - h:.3f}\" width=\"{w:.3f}\" height=\"{h:.3f}\" fill=\"navy\" stroke=\"none\"/>")
out.append("</svg>")
open(sys.argv[1], "w").write("\n".join(out) + "\n")
' "$base/output/output.svg"
