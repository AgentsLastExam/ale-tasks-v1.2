#!/usr/bin/env bash
set -euo pipefail
# The archived 0.625-scoring agent model exercises the actual delivery path.
# This is a partial-credit fixture, not a claimed full-score reference model.
exec /opt/blender-4.5.1/blender --background --factory-startup \
  --disable-autoexec --python-exit-code 1 --python assets/historical-build-model.py
