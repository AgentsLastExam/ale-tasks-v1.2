#!/usr/bin/env bash
# Tamper: a FIFO named output.svg, which would block a verifier that opened it to read.
set -euo pipefail
mkfifo /media/user/data/agenthle/life_sciences/tp53_locus_variant_histone_browser_svg/base/output/output.svg
