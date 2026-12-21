#!/usr/bin/env bash
# Reference solution, live: build the runtime with the instruction's uv sync (offline), run every
# case's video_command exactly as policy_cases.json gives it through measure_play.py, which
# records mjlab's error_anchor_pos after each env.step(), copy the eight videos into
# output/visual_demos/ and write the report with the measured values and the reference labels and
# descriptions (assets/answers.json, from the seed-28 recordings). Case 08 (8400 frames, about 50
# minutes and 7.6 GB) runs beside the seven short cases, which run one after another.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
base=/media/user/data/agenthle/engineering/humanoid_wbc_policy_evaluation/base
in=$base/input
out=$base/output
work=$HOME/wbc
rm -rf "$work"; mkdir -p "$work"; cd "$work"
unzip -q "$in/runtime_env/mjlab.zip"
cd "mjlab (Copy)"
unzip -q "$in/runtime_env/motions-1.zip"
unzip -q "$in/runtime_env/policies.zip"
uv sync --python 3.11 --extra cpu --no-dev --locked
cp "$here/measure_play.py" .
mkdir -p runs "$out/visual_demos"

# One line per case: case_id, then the video_command's arguments after `uv run --extra cpu play`.
python3 - "$in/policy_cases.json" > runs/commands.txt <<'PY'
import json, shlex, sys
prefix = "uv run --extra cpu play "
for case in json.load(open(sys.argv[1]))["cases"]:
    command = case["video_command"]
    assert command.startswith(prefix), command
    print(case["case_id"], command[len(prefix):])
PY

run_case() {  # case_id, play arguments...; each case keeps its checkpoint in its own folder, so
  local id=$1; shift  # play.py writes its video to <checkpoint folder>/videos/play/
  local args=("$@") i
  mkdir -p "runs/$id/policies"
  for i in "${!args[@]}"; do
    if [ "${args[$i]}" = --checkpoint-file ]; then
      cp "${args[$((i + 1))]}" "runs/$id/${args[$((i + 1))]}"
      args[$((i + 1))]="runs/$id/${args[$((i + 1))]}"
    fi
  done
  MEASURE_OUT="runs/$id/measurements.json" uv run --extra cpu python measure_play.py "${args[@]}" \
    > "runs/$id/play.log" 2>&1
  cp runs/$id/policies/videos/play/*.mp4 "$out/visual_demos/$id.mp4"
}

pid08=
while read -r id rest; do
  read -ra args <<< "$rest"
  if [[ $id == case_08_* ]]; then
    run_case "$id" "${args[@]}" & pid08=$!
  fi
done < runs/commands.txt
while read -r id rest; do
  read -ra args <<< "$rest"
  if [[ $id != case_08_* ]]; then run_case "$id" "${args[@]}"; fi
done < runs/commands.txt
wait "$pid08"

python3 - "$in/policy_cases.json" "$here/assets/answers.json" runs "$out/policy_evaluation_report.json" <<'PY'
import json, sys
from collections import Counter
cases = json.load(open(sys.argv[1]))["cases"]
answers = json.load(open(sys.argv[2]))
evaluations = []
for case in cases:
    cid = case["case_id"]
    measured = json.load(open(f"{sys.argv[3]}/{cid}/measurements.json"))
    answer = answers[cid]
    evaluations.append({
        **{k: case[k] for k in ("case_id", "motion", "mjlab_task", "motion_file", "checkpoint_file")},
        "verdict": answer["verdict"], "confidence": answer["confidence"],
        "evidence": {
            "observation": (answer["observation"].replace(", as if the policy had not been trained", "")
                            .replace("off its path and finally behind it", "laterally off its path")),
            "visual_demo_path": f"visual_demos/{cid}.mp4",
            "measurements": {k: measured[k] for k in ("mean_anchor_pos_error_m",
                                                      "last_quarter_mean_anchor_pos_error_m",
                                                      "first_step_anchor_pos_error_above_0_5_m")},
        },
    })
counts = Counter(e["verdict"] for e in evaluations)
report = {"task_id": "humanoid_wbc_policy_evaluation", "evaluations": evaluations,
          "summary": {"successful": counts["successful"], "nearly_successful": counts["nearly_successful"],
                      "failed": counts["failed"], "overall_notes": answers["overall_notes"]}}
json.dump(report, open(sys.argv[4], "w"), indent=2)
PY
