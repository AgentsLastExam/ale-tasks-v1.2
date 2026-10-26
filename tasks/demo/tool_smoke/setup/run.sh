#!/usr/bin/env bash
# Nothing to stage. The subject of this task is the agent's own tool surface, which is
# already present — what setup must guarantee is that no previous report is left behind
# to be scored a second time.
set -euo pipefail

install -d -o user -g user /home/user/output
rm -f /home/user/output/tool_report.json
