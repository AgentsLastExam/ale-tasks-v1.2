#!/usr/bin/env bash
set -euo pipefail
# Original v1.1 synthetic positive fixture: checks the NIfTI evaluator but
# does not demonstrate that the interactive Slicer workflow is usable.
/home/user/scene2_resample/base/software/launch_gui.sh --dry-run >/tmp/scene2-launch-dry-run.log
PYTHONPATH=/home/user/.local/lib/python3.10/site-packages \
    /usr/bin/python3.10 assets/positive_fixture.py
