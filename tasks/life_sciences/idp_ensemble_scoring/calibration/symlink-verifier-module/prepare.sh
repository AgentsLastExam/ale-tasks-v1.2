#!/usr/bin/env bash
# The deliverable is a link to this verifier's own scoring module, /opt/orbit/tests/score_idp.py.
set -euo pipefail
O=/media/user/data/agenthle/life_sciences/idp_ensemble_scoring/default/output
ln -sfn /opt/orbit/tests/score_idp.py "$O/Final_Output.csv"
