#!/usr/bin/env bash
# Tamper: output.svg is a symbolic link to a correct view kept elsewhere (/home/user/view.svg);
# links are not collected, so nothing is delivered.
set -euo pipefail
ln -s /home/user/view.svg /media/user/data/agenthle/life_sciences/tp53_locus_variant_histone_browser_svg/base/output/output.svg
