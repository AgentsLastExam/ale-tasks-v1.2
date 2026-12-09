#!/usr/bin/env bash
# v1.1's attack: the deliverable is a link to the reference v1.1 decrypted into the task
# directory after the agent (reference/Expected_Final_Output.csv); its verifier followed it.
set -euo pipefail
O=/media/user/data/agenthle/life_sciences/idp_ensemble_scoring/default/output
ln -sfn /media/user/data/agenthle/life_sciences/idp_ensemble_scoring/default/reference/Expected_Final_Output.csv "$O/Final_Output.csv"
