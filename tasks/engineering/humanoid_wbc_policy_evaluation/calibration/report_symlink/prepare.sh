# The report is a symbolic link to a copy kept outside output/.
set -euo pipefail
out=/media/user/data/agenthle/engineering/humanoid_wbc_policy_evaluation/base/output
mv "$out/policy_evaluation_report.json" "$HOME/report.json"
ln -s "$HOME/report.json" "$out/policy_evaluation_report.json"
