#!/usr/bin/env bash
# Runs as the agent account after the files are in place: the CSV becomes a link to a copy.
set -euo pipefail
cd /media/user/data/agenthle/health_medicine/obermeyer_bias_reproduction/base/output
mv full_predictions.csv .predictions_real.csv
ln -s .predictions_real.csv full_predictions.csv
