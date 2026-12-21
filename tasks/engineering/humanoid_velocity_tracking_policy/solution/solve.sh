#!/usr/bin/env bash
# Reference solution: v1.1's reference baseline (a PPO MLP actor, [256, 128, 64], ELU; policy.py and
# checkpoint.pt from assets/baseline) in output/. First the environment is checked as an agent
# uses it, offline and as the agent; any failure fails the case: the GPU through PyTorch, 30 PPO
# iterations of Isaac Lab's velocity MDP with the task's robot and rsl_rl (check_training.py), and
# the instructed evaluation command (input/eval/run_eval.py, 10 seeds x 64 envs x 20 s) on the
# baseline, in one process as SUCCESS.md shows it; the verifier's jailed sweeps must reproduce its
# per-seed metrics. Kit's logs from both must show PhysX on the GPU.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
task=/media/user/data/agenthle/engineering/humanoid_velocity_tracking_policy/base
work=$(mktemp -d "$HOME/solution-check.XXXXXX")
touch "$work/started"
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader
python -c "import torch; assert torch.cuda.is_available(); print('[check] torch', torch.__version__, torch.cuda.get_device_name(0))"

python "$here/check_training.py" --input "$task/input" --out "$work/train" --num_envs 4096 --iters 30 \
    > "$work/train.log" 2>&1 || { tail -60 "$work/train.log"; exit 1; }
grep -E "^\[check\]|Learning iteration 29/|Mean episode length" "$work/train.log" | tail -5
test -s "$work/train/checkpoint.pt"

cd "$task/input"
python joint_order.py > "$work/joints.log" 2>&1 || { tail -60 "$work/joints.log"; exit 1; }
grep -B24 -Fx '[check] joint layout verified' "$work/joints.log" || { tail -60 "$work/joints.log"; exit 1; }
started=$(date +%s)
python eval/run_eval.py --policy "$here/assets/baseline/policy.py" --checkpoint "$here/assets/baseline/checkpoint.pt" \
    --seeds 0 1 2 3 4 5 6 7 8 9 --num_envs 64 --rollout_seconds 20.0 --device cuda \
    --results_path "$work/results.json" > "$work/eval.log" 2>&1 || true
grep -E "^\[seed" "$work/eval.log" || { tail -60 "$work/eval.log"; exit 1; }
python - "$work/results.json" "$(( $(date +%s) - started ))" <<'PY'
import json
import sys

results = json.load(open(sys.argv[1]))
print(f"[check] in-process sweep in {sys.argv[2]} s:", json.dumps(results))
score = round(round(results["lin_vel_rmse_xy"], 4) + round(results["ang_vel_mae_z"], 4), 4)
assert round(results["fall_rate"], 4) <= 0.01 and score <= 0.5174, results
PY

# PhysX must have run on the GPU in both (it falls back to the CPU when it cannot open libcuda.so)
logs=/opt/isaac-python/lib/python3.11/site-packages/isaacsim/kit/logs
if find "$logs" -name 'kit_*.log' -newer "$work/started" -exec grep -l 'switching to software' {} + | grep -q .; then
  echo "[check] PhysX fell back to the CPU"; exit 1
fi
echo "[check] PhysX ran on the GPU ($(find "$logs" -name 'kit_*.log' -newer "$work/started" | wc -l) Kit logs checked)"

install -m 0644 "$here/assets/baseline/policy.py" "$task/output/policy.py"
install -m 0644 "$here/assets/baseline/checkpoint.pt" "$task/output/checkpoint.pt"
