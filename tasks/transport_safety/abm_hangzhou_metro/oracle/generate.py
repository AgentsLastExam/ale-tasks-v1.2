"""Generate a seeded positive fixture from the v1.1 public evaluator model."""

import csv
import json
import math
import sys
from pathlib import Path

from public_model import CONTRACT_VERSION, simulate

input_dir, output_dir = map(Path, sys.argv[1:])
seed = 42
simulation = simulate(input_dir, seed)
output_dir.mkdir(parents=True, exist_ok=True)
fields = [
    "card_id",
    "o_station",
    "d_station",
    "start_time",
    "end_time_simulate",
    "transfer_times",
    "end_time_real",
    "duration_simulation",
    "duration_real",
]
count = sum_real = sum_real_sq = sum_diff = sum_diff_sq = 0
with (output_dir / "passenger_records.csv").open(
    "w", encoding="utf-8", newline=""
) as handle:
    writer = csv.writer(handle, lineterminator="\n")
    writer.writerow(fields)
    for index, trip in enumerate(simulation.trips):
        end = simulation.ends[index]
        if end is None:
            continue
        real = (trip[4] - trip[3]) % 1440
        duration = end - trip[3]
        diff = duration - real
        writer.writerow(
            (*trip[:4], end, simulation.transfers[index], trip[4], duration, real)
        )
        count += 1
        sum_real += real
        sum_real_sq += real * real
        sum_diff += diff
        sum_diff_sq += diff * diff
denominator = sum_real_sq - sum_real * sum_real / count
metrics = {
    "R2": 1 - sum_diff_sq / denominator if denominator > 0 else 0.0,
    "RMSE": math.sqrt(sum_diff_sq / count),
    "Total passengers": count,
    "std(sim-real)": math.sqrt(max(0.0, sum_diff_sq / count - (sum_diff / count) ** 2)),
}
(output_dir / "validation_report.txt").write_text(
    "".join(f"{key} = {value}\n" for key, value in metrics.items()), encoding="utf-8"
)
(output_dir / "simulation_manifest.json").write_text(
    json.dumps({"contract_version": CONTRACT_VERSION, "seed": seed}) + "\n",
    encoding="utf-8",
)
print(json.dumps({"diagnostics": simulation.diagnostics, "metrics": metrics}))
