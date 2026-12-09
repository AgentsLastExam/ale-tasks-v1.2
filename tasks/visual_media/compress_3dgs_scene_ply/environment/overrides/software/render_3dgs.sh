#!/usr/bin/env bash
# The official render.py. Pass --model_path and its other arguments.
export PYTHONPATH=/opt/gaussian-splatting${PYTHONPATH:+:$PYTHONPATH}
exec python /opt/gaussian-splatting/render.py "$@"
