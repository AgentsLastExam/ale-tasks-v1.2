#!/usr/bin/env bash
# Put the probe where the instruction says it is, and nothing else.
#
# The probe used to run here. That was wrong even before the network model changed, and
# the change made it visibly wrong: setup runs as the framework with the network open, so
# what it observed was never what the agent would meet. It reported the framework's reach
# and the verifier read it as the agent's.
set -euo pipefail

mkdir -p /ale/input /ale/output
# A task's own files land in the work directory when it declares no assets; this task
# names a fixed path in its instruction, so setup puts it there.
cp "${ALE_WORK_DIR}/probe.sh" /ale/input/probe.sh
chmod 0755 /ale/input/probe.sh
