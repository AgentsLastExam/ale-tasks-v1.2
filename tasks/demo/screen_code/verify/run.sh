#!/usr/bin/env bash
# Compare what the agent wrote with the code that was on screen.
#
# /home/user/reference exists only now: it is a verify-stage asset, absent for the whole agent
# phase. That is what makes reading the screen the only route.
set -euo pipefail

expected="$(tr -d '[:space:]' < /home/user/reference/code.txt)"
actual="$(tr -d '[:space:]' < /home/user/output/code.txt 2>/dev/null || true)"

if [ -n "$actual" ] && [ "$actual" = "$expected" ]; then
    printf '{"rewards": {"reward": 1.0}}' > "$ALE_VERDICT_PATH"
else
    printf '{"rewards": {"reward": 0.0}}' > "$ALE_VERDICT_PATH"
fi
