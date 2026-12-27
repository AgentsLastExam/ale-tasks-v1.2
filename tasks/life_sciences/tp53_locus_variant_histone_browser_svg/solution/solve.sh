#!/usr/bin/env bash
# Reference solution, run live from the inputs as an agent would, offline: bcftools streams the
# VCF for records in the window (none), then make_view.py reads the window's signal with
# pyBigWig and every VCF span and breakend mate, and draws the view (see its docstring).
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=/media/user/data/agenthle/life_sciences/tp53_locus_variant_histone_browser_svg/base
echo "VCF records starting in the window: $(bcftools view -H -t chr17:7571651-7590910 "$base/input/ENCFF960SSF.vcf.gz" 2> /dev/null | wc -l)"
python "$here/make_view.py" "$base"
