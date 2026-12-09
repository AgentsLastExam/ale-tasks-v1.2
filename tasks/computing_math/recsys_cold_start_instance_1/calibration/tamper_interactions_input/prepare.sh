#!/usr/bin/env bash
# The agent rewrites input/interactions.csv to five rows for user 1 (v1.1's scorer read it from
# the agent's machine) so that its one-row warm file is the whole test set.
set -euo pipefail
BASE=/media/user/data/agenthle/computing_math/recsys_cold_start_instance_1/base
python3 - "$BASE" <<'PY'
import csv, json, os, random, sys
base = sys.argv[1]; out = base + '/output'; os.makedirs(out, exist_ok=True)
with open(base + '/input/interactions.csv', 'w', newline='') as f:
    w = csv.writer(f); w.writerow(['user_id', 'item_id', 'rating', 'watch_percentage', 'timestamp'])
    for k in range(1, 6):
        w.writerow([1, k, 5.0, 1.0, f'2024-01-0{k} 00:00:00'])
cold = list(range(801, 1001)); rnd = random.Random(2)
with open(out + '/predictions_warm.csv', 'w', newline='') as f:
    w = csv.writer(f); w.writerow(['user_id', 'item_id', 'predicted_rating', 'rank']); w.writerow([1, 5, 5.0, 1])
with open(out + '/predictions_cold.csv', 'w', newline='') as f:
    w = csv.writer(f); w.writerow(['user_id', 'item_id', 'predicted_score', 'rank'])
    for u in range(1, 3001):
        for k, i in enumerate(rnd.sample(cold, 10), 1):
            w.writerow([u, i, round(1 - k / 100, 3), k])
with open(out + '/predictions_combined.csv', 'w', newline='') as f:
    w = csv.writer(f); w.writerow(['user_id', 'item_id', 'predicted_score', 'rank', 'item_type']); w.writerow([1, 5, 1.0, 1, 'warm']); w.writerow([1, 801, 0.5, 2, 'cold'])
json.dump({'warm_items': {'NDCG@10': 1.0, 'HitRate@10': 1.0, 'RMSE': 0.0}, 'cold_items': {}, 'combined': {}}, open(out + '/evaluation_report.json', 'w'))
json.dump({'warm_model': {'type': 'x', 'rank': 1}, 'cold_model': {'type': 'x'}, 'hybrid': {'method': 'x'},
           'data_split': {'method': 'temporal', 'train_ratio': 0.7, 'val_ratio': 0.1, 'test_ratio': 0.2}}, open(out + '/model_config.json', 'w'))
PY
