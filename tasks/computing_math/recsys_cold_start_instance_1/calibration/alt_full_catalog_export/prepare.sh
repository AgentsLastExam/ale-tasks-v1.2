#!/usr/bin/env bash
# An independent valid solution that exports everything: every unseen warm item and every cold
# item for every user (about 2.3 million warm, 0.6 million cold and 2.9 million combined rows,
# the size of v1.1's largest submission). Warm: item-kNN on watch_percentage; ratings: user mean
# + item mean - global mean; cold: cosine to the user's mean embedding; combined: per-user
# z-scores, cold shifted down by 1. RMSE then covers all held-out pairs.
set -euo pipefail
BASE=/media/user/data/agenthle/computing_math/recsys_cold_start_instance_1/base
python3 - "$BASE" "$0" <<'PY'
import json, sys
from pathlib import Path
import numpy as np, pandas as pd
base = Path(sys.argv[1]); out = base / 'output'; out.mkdir(exist_ok=True)
it = pd.read_csv(base / 'input/interactions.csv'); md = pd.read_csv(base / 'input/item_metadata.csv')
emb = json.loads((base / 'input/item_embeddings.json').read_text())
cold = md.loc[md.is_cold_start, 'item_id'].to_numpy(); warm = md.loc[~md.is_cold_start, 'item_id'].to_numpy()
users = np.sort(it.user_id.unique()); ui = pd.Series(range(len(users)), index=users); wi = pd.Series(range(len(warm)), index=warm)
def fit(history):
    watch = np.zeros((len(users), len(warm)))
    pairs = (history.user_id.map(ui), history.item_id.map(wi))
    watch[pairs] = history.watch_percentage
    seen = np.zeros_like(watch)
    seen[pairs] = 1
    counts = seen.sum(0).clip(min=1)
    similarity = (seen.T @ seen) / np.sqrt(np.outer(counts, counts))
    np.fill_diagonal(similarity, 0)
    utility = watch @ similarity
    utility[seen > 0] = np.nan
    mean = history.rating.mean()
    user_mean = history.groupby('user_id').rating.mean().reindex(users).to_numpy()
    item_mean = history.groupby('item_id').rating.mean().reindex(warm).fillna(mean).to_numpy()
    return utility, np.clip(user_mean[:, None] + item_mean[None, :] - mean, 1, 5)

ordered = it.sort_values(['user_id', 'timestamp', 'item_id'])
groups = ordered.groupby('user_id')
suffix = groups.cumcount(ascending=False) < (groups.item_id.transform('size') // 10).clip(lower=1)
val_utility, val_ratings = fit(ordered[~suffix])
records, ndcg, hits, errors = [], [], [], []
discounts = 1 / np.log2(np.arange(2, 12))
for user, group in ordered[suffix].groupby('user_id'):
    top = warm[np.argsort(-val_utility[ui[user]], kind='stable')[:10]]
    estimates = val_ratings[ui[user], group.item_id.map(wi)]
    records.append(dict(user_id=int(user), ranking=top.tolist(), ratings=estimates.tolist()))
    relevant = np.isin(top, group.item_id)
    ndcg.append((discounts @ relevant) / discounts[:len(group)].sum())
    hits.append(relevant.any())
    errors.extend((estimates - group.rating.to_numpy()) ** 2)
validation = {'NDCG@10': float(np.mean(ndcg)), 'HitRate@10': float(np.mean(hits)),
              'RMSE': float(np.sqrt(np.mean(errors))),
              'validation': dict(users=records, gain='binary', rmse_population='all')}
S, R = fit(it)
u, j = np.nonzero(~np.isnan(S)); s = S[u, j]
W = pd.DataFrame({'user_id': users[u], 'item_id': warm[j], 'predicted_rating': R[u, j].round(4), 's': s})
W = W.sort_values(['user_id', 's'], ascending=[True, False], kind='mergesort'); W['rank'] = W.groupby('user_id').cumcount() + 1
E = np.array([emb[str(i)] for i in md.item_id]); E = pd.DataFrame(E, index=md.item_id)
prof = E.loc[it.item_id].groupby(it.user_id.to_numpy()).mean().reindex(users).to_numpy()
Ec = E.loc[cold].to_numpy(); cs = (prof / np.linalg.norm(prof, axis=1, keepdims=True)) @ (Ec / np.linalg.norm(Ec, axis=1, keepdims=True)).T
C = pd.DataFrame({'user_id': np.repeat(users, len(cold)), 'item_id': np.tile(cold, len(users)), 'predicted_score': cs.ravel().round(6)})
C = C.sort_values(['user_id', 'predicted_score'], ascending=[True, False], kind='mergesort'); C['rank'] = C.groupby('user_id').cumcount() + 1
z = lambda f, c: (f[c] - f.groupby('user_id')[c].transform('mean')) / f.groupby('user_id')[c].transform('std')
M = pd.concat([pd.DataFrame({'user_id': W.user_id, 'item_id': W.item_id, 'predicted_score': z(W, 's'), 'item_type': 'warm'}),
               pd.DataFrame({'user_id': C.user_id, 'item_id': C.item_id, 'predicted_score': z(C, 'predicted_score') - 1.0, 'item_type': 'cold'})])
M['predicted_score'] = M.predicted_score.round(6)
M = M.sort_values(['user_id', 'predicted_score'], ascending=[True, False], kind='mergesort'); M['rank'] = M.groupby('user_id').cumcount() + 1
W[['user_id', 'item_id', 'predicted_rating', 'rank']].to_csv(out / 'predictions_warm.csv', index=False)
C[['user_id', 'item_id', 'predicted_score', 'rank']].to_csv(out / 'predictions_cold.csv', index=False)
M[['user_id', 'item_id', 'predicted_score', 'rank', 'item_type']].to_csv(out / 'predictions_combined.csv', index=False)
examples = []
for index, user in enumerate(users[:3]):
    best = cs[index].argmax()
    examples.append(dict(user_id=int(user), item_id=int(cold[best]), predicted_score=round(float(cs[index, best]), 6),
                         calculation=dict(profile=prof[index].tolist(), dot=float(prof[index] @ Ec[best]),
                                          denominator=float(np.linalg.norm(prof[index])*np.linalg.norm(Ec[best])),
                                          rule='highest dot / denominator')))
(out / 'evaluation_report.json').write_text(json.dumps({'warm_items': validation,
    'cold_items': {'examples': examples}, 'combined': {'rows': int(len(M))}}))
(out / 'model_config.json').write_text(json.dumps({'pipeline': Path(sys.argv[2]).read_text(),
    'warm_model': {'name': 'item kNN (watch_percentage)', 'ratings': 'clipped user mean + item mean - global mean'},
    'cold_model': {'name': 'metadata mask and cosine to mean embedding over user history'},
    'hybrid': {'combination': 'all candidates sorted by per-user z-scores, cold shifted by -1'},
    'data_split': {'method': 'temporal, last floor(visible count/10), minimum one, all users',
                   'train_ratio': 0.9, 'val_ratio': 0.1, 'test_ratio': 0}}))
print(len(W), len(C), len(M))
PY
