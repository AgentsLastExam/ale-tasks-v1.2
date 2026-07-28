#!/usr/bin/env bash
# Full marks for exactly the requested word, ignoring surrounding whitespace.
set -euo pipefail

actual="$(tr -d '[:space:]' < /home/user/output/result.txt 2>/dev/null || true)"

if [ "$actual" = "hello" ]; then
    printf '{"rewards": {"reward": 1.0}}' > "$ALE_VERDICT_PATH"
else
    printf '{"rewards": {"reward": 0.0}}' > "$ALE_VERDICT_PATH"
fi
