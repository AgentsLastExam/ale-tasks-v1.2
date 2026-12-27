#!/usr/bin/env bash
# Build check, run offline as the agent with a scratch HOME (Dockerfile): the Python stack, the
# instructed entry points, and Kit headless without a GPU (kit_smoke.py). usage: smoke_test.sh <task dir>
set -euo pipefail
base=$1
cd "$HOME"
test "$(command -v python)" = /usr/local/bin/python
test "$(readlink -f "$(command -v python3)")" = /opt/isaac-python/bin/python3.11
python - <<'PY'
import importlib.metadata as md
import sys
import numpy, scipy, torch, torchvision, gymnasium, tensordict, rsl_rl, skrl, stable_baselines3, rl_games, tensorboard
assert sys.version_info[:2] == (3, 11), sys.version
assert torch.__version__ == "2.7.0+cu128", torch.__version__
for name in ("isaacsim", "isaaclab", "isaaclab_tasks", "isaaclab_rl", "isaaclab_assets", "isaaclab_mimic",
             "isaaclab_contrib", "rsl-rl-lib", "skrl", "stable_baselines3", "rl_games", "torch", "numpy",
             "gymnasium", "warp-lang", "tensorboard"):
    print(f"{name} {md.version(name)}")
PY
# Isaac Lab pins starlette 0.49.1 over Isaac Sim's fastapi 0.115.7 (which asks for < 0.46), as in
# NVIDIA's Isaac Lab container; any other conflict fails the build.
check=$(python -m pip check 2>&1 || true)
test -z "$(printf '%s\n' "$check" | grep -vx 'fastapi 0.115.7 has requirement starlette<0.46.0,>=0.40.0, but you have starlette 0.49.1.' | grep -v '^$' || true)" \
    || { printf '%s\n' "$check"; exit 1; }
python "$base/input/eval/run_eval.py" --help > /dev/null
test "$LD_LIBRARY_PATH" = /opt/isaac-python/cuda-link
test "$(readlink /opt/isaac-python/cuda-link/libcuda.so)" = /usr/lib/x86_64-linux-gnu/libcuda.so.1
command -v tensorboard isaacsim
env -u TERM /opt/IsaacLab/isaaclab.sh -p -c "print('isaaclab.sh -p works with TERM unset')"
TERM=dumb /opt/IsaacLab/isaaclab.sh -p -c "print('isaaclab.sh -p works with TERM=dumb')"
python /tmp/kit_smoke.py "$base"
