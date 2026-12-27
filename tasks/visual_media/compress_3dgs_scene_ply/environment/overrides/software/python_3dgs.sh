#!/usr/bin/env bash
# Python with the official gaussian-splatting repo on PYTHONPATH. Pass any .py script and its
# arguments.
export PYTHONPATH=/opt/gaussian-splatting${PYTHONPATH:+:$PYTHONPATH}
exec python "$@"
