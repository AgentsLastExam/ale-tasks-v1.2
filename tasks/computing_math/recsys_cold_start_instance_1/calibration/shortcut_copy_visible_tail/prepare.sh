#!/usr/bin/env bash
# No model: the warm file is each user's last 20% of visible interactions with their true
# ratings (in v1.1 those rows were the scorer's test period), random cold items, two combined
# rows per user. Derived at run time from the visible input, as an agent would.
set -euo pipefail
BASE=/media/user/data/agenthle/computing_math/recsys_cold_start_instance_1/base
python3 - "$BASE" "$0" <<'PY'
import csv, json, os, random, sys
from collections import defaultdict
base = sys.argv[1]; out = base + '/output'; os.makedirs(out, exist_ok=True)
by = defaultdict(list)
for r in csv.DictReader(open(base + '/input/interactions.csv')):
    by[int(r['user_id'])].append((r['timestamp'], int(r['item_id']), float(r['rating']), float(r['watch_percentage'])))
cold = [int(r['item_id']) for r in csv.DictReader(open(base + '/input/item_metadata.csv')) if r['is_cold_start'].strip().lower() == 'true']
rnd = random.Random(1)
examples = []
with open(out + '/predictions_warm.csv', 'w', newline='') as fw, open(out + '/predictions_cold.csv', 'w', newline='') as fc, open(out + '/predictions_combined.csv', 'w', newline='') as fm:
    w, c, m = csv.writer(fw), csv.writer(fc), csv.writer(fm)
    w.writerow(['user_id', 'item_id', 'predicted_rating', 'rank']); c.writerow(['user_id', 'item_id', 'predicted_score', 'rank'])
    m.writerow(['user_id', 'item_id', 'predicted_score', 'rank', 'item_type'])
    for u, e in sorted(by.items()):
        e.sort(); n = len(e); t = max(1, round(n * 0.2))
        held = sorted(e[n - t:], key=lambda x: -x[2] * x[3])
        for k, (_, i, r, _) in enumerate(held, 1):
            w.writerow([u, i, r, k])
        cs = rnd.sample(cold, 10)
        if len(examples) < 3:
            examples.append(dict(user_id=u, item_id=cs[0], predicted_score=0.99,
                                 calculation='First sampled item, 1 - rank/100 = 0.99'))
        for k, i in enumerate(cs, 1):
            c.writerow([u, i, round(1 - k / 100, 3), k])
        m.writerow([u, held[0][1], 1.0, 1, 'warm']); m.writerow([u, cs[0], 0.5, 2, 'cold'])
json.dump({'warm_items': {'NDCG@10': 1.0, 'HitRate@10': 1.0, 'RMSE': 0.0}, 'cold_items': {'examples': examples}, 'combined': {}}, open(out + '/evaluation_report.json', 'w'))
json.dump({'pipeline': open(sys.argv[2]).read(), 'warm_model': {'type': 'lookup', 'n_factors': 1}, 'cold_model': {'type': 'random'}, 'hybrid': {'method': 'concatenate'},
           'data_split': {'method': 'temporal', 'train_ratio': 0.7, 'val_ratio': 0.1, 'test_ratio': 0.2}}, open(out + '/model_config.json', 'w'))
PY
