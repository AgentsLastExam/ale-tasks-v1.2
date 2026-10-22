#!/usr/bin/env bash
set -euo pipefail
# Candidate R code must not inherit the framework's identity or judge credentials.
unset ALE_STAGE_DIR ALE_VERDICT_PATH ALE_VERIFICATION_PATH ALE_VERIFY_CONFIG_PATH
unset ALE_TASK_INSTRUCTION_PATH ALE_TASK_PARAMETERS_PATH ALE_AGENT_JUDGE_LOG_PATH
unset ALE_LLM_JUDGE_LOG_PATH
unset ALE_TRAJECTORY_PATH ALE_EPISODE_ID ALE_PARAMS_JSON
for name in $(compgen -e); do
  case "$name" in *KEY*|*TOKEN*|*SECRET*|*PASSWORD*) unset "$name" ;; esac
done
export HOME=/home/user
exec /usr/sbin/runuser -u user -- /opt/R/4.3.2/bin/Rscript "$@"
