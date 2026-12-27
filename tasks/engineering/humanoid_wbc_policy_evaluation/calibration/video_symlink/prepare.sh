# Case 03's video is a symbolic link to the recording kept outside output/.
set -euo pipefail
out=/media/user/data/agenthle/engineering/humanoid_wbc_policy_evaluation/base/output
mv "$out/visual_demos/case_03_sitting_chair_7zlbjqi4.mp4" "$HOME/case_03_sitting_chair_7zlbjqi4.mp4"
ln -s "$HOME/case_03_sitting_chair_7zlbjqi4.mp4" "$out/visual_demos/case_03_sitting_chair_7zlbjqi4.mp4"
