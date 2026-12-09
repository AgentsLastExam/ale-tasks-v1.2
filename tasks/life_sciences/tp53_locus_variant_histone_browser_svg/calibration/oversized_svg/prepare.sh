#!/usr/bin/env bash
# A correct view padded with a 65 MiB XML comment: over the verifier's 64 MiB size limit.
set -euo pipefail
python - /home/user/view.svg /media/user/data/agenthle/life_sciences/tp53_locus_variant_histone_browser_svg/base/output/output.svg <<'PY'
import sys
head, body = open(sys.argv[1]).read().split("\n", 1)
with open(sys.argv[2], "w") as out:
    out.write(head + "\n<!--")
    for _ in range(65):
        out.write("x" * (1 << 20))
    out.write("-->\n" + body)
PY
rm /home/user/view.svg
