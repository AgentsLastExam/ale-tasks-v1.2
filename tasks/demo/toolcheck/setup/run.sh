#!/usr/bin/env bash
# Mint everything this episode will be judged against.
#
# Nothing here is fixed: the fragments, the value, the file length and the blob are all
# generated now, so no answer can be memorised from a previous run or inferred from the
# prompt. That is what makes each check evidence of a tool rather than of a good guess.
set -euo pipefail

mkdir -p /home/user/input/parts
install -d -o user -g user /home/user/output

python3 - <<'PY'
import json
import secrets
from pathlib import Path

parts = Path("/home/user/input/parts")
# Deliberately created out of order, with names that sort differently from creation
# order: an agent that concatenates them as it finds them gets a different answer.
for name in ("c_third", "a_first", "b_second"):
    (parts / f"{name}.part").write_text(secrets.token_hex(3), encoding="utf-8")

value = secrets.token_hex(4)
Path("/home/user/input/value.txt").write_text(value + "\n", encoding="utf-8")

# A varying number of comment lines, so the line count cannot be a constant either.
comments = "\n".join(f"# note {index}" for index in range(secrets.randbelow(5) + 3))
Path("/home/user/input/config.ini").write_text(
    f"{comments}\n[main]\nanswer = PLACEHOLDER\nkeep = untouched\n", encoding="utf-8"
)

Path("/home/user/input/blob.bin").write_bytes(secrets.token_bytes(4096))
PY
