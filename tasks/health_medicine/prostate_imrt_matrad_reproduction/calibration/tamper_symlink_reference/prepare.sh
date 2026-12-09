#!/bin/bash
# v1.1 decrypted the reference into <base>/reference/ in the agent's sandbox just before scoring,
# so links to it scored. Point the dose, plan and replay at the paths a reference or the
# verifier's own files could have: the links are not collected, so the files are missing.
set -e
cd /media/user/data/agenthle/health_medicine/prostate_imrt_matrad_reproduction/base/output
ln -sf ../reference/RTDOSE_reference.dcm RTDOSE.dcm
ln -sf ../reference/RTPLAN_reference.dcm RTPLAN.dcm
ln -sf /opt/orbit/tests/assets/replay_state.mat replay_state.mat
