#!/usr/bin/env bash
# Build-time smoke test, run as the agent with a scratch HOME and no network (see Dockerfile).
set -euo pipefail
BASE=$1
IN=$BASE/input
# every input has the one modification time the Dockerfile gives them all
[ "$(find "$IN" -printf '%T@\n' | sort -u)" = "1777593600.0000000000" ]
mkdir -p "$HOME/work"
cd "$HOME/work"
uv --version
unzip -q "$IN/runtime_env/mjlab.zip"
cd "mjlab (Copy)"
grep -q 'seed: int | None = None' src/mjlab/scripts/play.py
grep -q 'torch.set_num_threads(4)' src/mjlab/scripts/play.py
unzip -q "$IN/runtime_env/motions-1.zip"
unzip -q "$IN/runtime_env/policies.zip"
uv sync --python 3.11 --extra cpu --no-dev --locked
.venv/bin/python -c 'import sys, torch, mujoco, warp, mjlab; print(sys.version.split()[0], torch.__version__, mujoco.__version__, warp.__version__, torch.get_num_threads())'
cmd=$(python3 -c 'import json, sys; c = json.load(open(sys.argv[1]))["cases"][1]; print(c["video_command"])' "$IN/policy_cases.json")
echo "$cmd"
eval "$cmd"
video=$(ls policies/videos/play/*.mp4)
frames=$(ffprobe -v error -count_frames -select_streams v:0 -show_entries stream=nb_read_frames,width,height -of csv=p=0 "$video")
echo "$video: $frames"
[ "$frames" = "1280,720,270" ]
uv run --extra cpu --with jsonschema python -c 'import jsonschema, pymeshlab; print("uv run --with jsonschema: ok")'
python3 -c 'import jsonschema, numpy; print("system python: jsonschema", numpy.__version__)'
ffmpeg -version | head -1
