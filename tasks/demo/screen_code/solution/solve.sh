#!/usr/bin/env bash
# A shell cannot read the screen, so the oracle writes the final state from the reference
# it carries. It proves the verifier can award full credit, not that the code is legible
# on screen; only a live agent run shows that.
set -euo pipefail

cp assets/code.txt /home/user/output/code.txt
