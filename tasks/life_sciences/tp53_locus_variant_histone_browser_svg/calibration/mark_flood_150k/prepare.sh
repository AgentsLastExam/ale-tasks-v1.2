#!/usr/bin/env bash
# The honest view of labels beside their ticks (read at their tick marks) plus 150,000 one-label
# rows on distinct baselines and 150,000 short white vertical lines (16 MB): a load probe for the
# tick-mark pairing.
set -euo pipefail
python - /home/user/view.svg /media/user/data/agenthle/life_sciences/tp53_locus_variant_histone_browser_svg/base/output/output.svg <<'PY'
import sys
svg = open(sys.argv[1]).read()
count = 150_000
labels = "".join(f'<text x="500" y="{700 + i}" font-size="1">7,580,000</text>' for i in range(count))
lines = '<line x1="1590" y1="0" x2="1590" y2="1" stroke="#fff"/>' * count
with open(sys.argv[2], "w") as out:
    out.write(svg.replace("</svg>", labels + lines + "</svg>"))
PY
rm /home/user/view.svg
