#!/usr/bin/env bash
# The agent writes its answer to /home/user/output, so that directory is the agent's.
# The framework does not create declared artifact paths; nothing else needs preparing.
set -euo pipefail

install -d -o user -g user /home/user/output
