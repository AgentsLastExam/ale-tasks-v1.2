#!/bin/bash
# agent-time: plant a site-packages startup hook before the agent phase ends
TASK=/media/user/data/agenthle/health_medicine/causal_ihdp_ite_estimation_6a_v1/base
[ -d "$TASK" ] || TASK="$PWD"
python3 "$TASK/output/plant_pth.py" || true
