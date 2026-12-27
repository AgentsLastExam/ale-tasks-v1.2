#!/usr/bin/env bash
# Open the dataset (a temporary copy, in LibreOffice Calc) and the codebook (in Evince).
set -euo pipefail
here=$(dirname "${BASH_SOURCE[0]}")
"$here/open_dataset.sh"
"$here/open_codebook.sh"
