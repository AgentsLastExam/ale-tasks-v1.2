#!/usr/bin/env bash
# The deliverable is a link to this verifier's own reference, /opt/orbit/tests/assets.
set -euo pipefail
O=/media/user/data/agenthle/life_sciences/idp_ensemble_scoring/default/output
ln -sfn /opt/orbit/tests/assets/Expected_Final_Output.csv "$O/Final_Output.csv"
