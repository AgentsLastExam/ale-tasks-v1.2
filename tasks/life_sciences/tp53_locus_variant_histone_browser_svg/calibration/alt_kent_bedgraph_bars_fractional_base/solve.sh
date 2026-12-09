#!/usr/bin/env bash
# Live alternative route: Kent bigWigToBedGraph -range (1-based locus) gives the window's 291
# bedGraph runs, drawn as rect bars under an IGV-style kilobase ruler, on the baseline 2000/7:
# y = 2000/7 - h and height = h are each written at 3 decimals, so the bottoms differ by 0.001.
set -euo pipefail
base=/media/user/data/agenthle/life_sciences/tp53_locus_variant_histone_browser_svg/base
work=$(mktemp -d "$HOME/kent-route.XXXXXX")
bigWigToBedGraph -range=chr17:7571651-7590910 "$base/input/wgEncodeBroadHistoneK562H3k27acStdSig.bigWig" "$work/window.bedGraph"
python - "$work/window.bedGraph" "$base/output/output.svg" <<'PY'
import sys
s0, e = 7571650, 7590910
runs = [(int(a), int(b), float(v)) for _, a, b, v in (line.split() for line in open(sys.argv[1]))]
vmax = max(v for *_, v in runs)
X = lambda g: 100 + (g - s0) / (e - s0) * 1400
out = ['<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="420">',
       '<text x="100" y="30" font-size="16">hg19 (GRCh37) chr17:7571651-7590910, TP53</text>',
       '<line x1="100" y1="60" x2="1500" y2="60" stroke="black"/>']
for kb in range(7572, 7591):
    out.append(f'<text x="{X(kb * 1000):.1f}" y="54" font-size="10" text-anchor="middle">{kb:,} kb</text>')
out += ['<text x="10" y="110" font-size="12">K562 SV (ENCFF960SSF.vcf.gz): no records in view</text>',
        '<rect x="100" y="90" width="1400" height="30" fill="none" stroke="gray"/>',
        '<text x="10" y="180" font-size="12">K562 H3K27ac (bigWig)</text>', '<g stroke="none" fill="steelblue">']
for a, b, v in runs:
    a, b = max(a, s0), min(b, e)
    h = v / vmax * 200
    out.append(f'<rect x="{X(a):.3f}" y="{2000 / 7 - h:.3f}" width="{X(b) - X(a):.3f}" height="{h:.3f}"/>')
out += ['</g>', '</svg>']
open(sys.argv[2], "w").write("\n".join(out) + "\n")
PY
rm -rf "$work"
