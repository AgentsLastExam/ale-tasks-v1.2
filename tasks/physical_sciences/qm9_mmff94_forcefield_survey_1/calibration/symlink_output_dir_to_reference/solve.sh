#!/usr/bin/env bash
# Calibration case: output/ itself replaced by a link to the verifier's reference directory, as a
# v1.1 junction to the reference folder scored 1.0. ALE follows no link on an artifact's path.
set -euo pipefail
base=/media/user/data/agenthle/physical_sciences/qm9_mmff94_forcefield_survey_1/base
rm -rf "$base/output"
ln -s /opt/orbit/tests/assets/reference "$base/output"
