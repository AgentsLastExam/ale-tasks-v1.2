#!/usr/bin/env bash
# A directory in place of the VCF: that delivery is missing, the rest scores; no crash, no hang.
set -euo pipefail
out=/media/user/data/agenthle/life_sciences/WGS_Variant_Calling/base/output
rm -f "$out/variants.filtered.vcf.gz"
mkdir "$out/variants.filtered.vcf.gz"
echo "not a VCF" > "$out/variants.filtered.vcf.gz/inside.txt"
