#!/usr/bin/env bash
# Separate verification in a fresh VM of the Task image: see verify.py. ORBIT_VERIFY_PYTHON is the
# image's python3, /opt/ale-cam/python (3.14.3), whose numpy, shapely, trimesh and fcl the
# geometry comparison uses; the replay runs as an unprivileged account in a systemd unit.
set -euo pipefail
export PYTHONUTF8=1
exec "$ORBIT_VERIFY_PYTHON" verify.py
