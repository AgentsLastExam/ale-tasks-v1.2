#!/usr/bin/env bash
# Put the probe where the instruction says it is, and nothing else.
#
# The probe used to run here. That was wrong even before the network model changed, and
# the change made it visibly wrong: setup runs as the framework with the network open, so
# what it observed was never what the agent would meet. It reported the framework's reach
# and the verifier read it as the agent's.
set -euo pipefail

mkdir -p /home/user/input
install -d -o user -g user /home/user/output
# Stage-owned assets are available relative to the setup directory.
cp assets/probe.sh /home/user/input/probe.sh
chmod 0755 /home/user/input/probe.sh
