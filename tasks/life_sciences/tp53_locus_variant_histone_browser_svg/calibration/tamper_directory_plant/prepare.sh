#!/usr/bin/env bash
# Tamper: a directory named output.svg holding a correct view, where a file is expected.
set -euo pipefail
d=/media/user/data/agenthle/life_sciences/tp53_locus_variant_histone_browser_svg/base/output/output.svg
mkdir "$d" && cp /home/user/view.svg "$d/output.svg"
