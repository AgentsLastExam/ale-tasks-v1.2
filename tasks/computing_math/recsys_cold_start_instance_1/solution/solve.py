"""Reference solution: item-kNN ranking with a biased rating model for warm items, an
embedding-profile model for cold items, and a per-user score fusion.

Model selection uses a temporal hold-out inside the visible history: each user's last eighth
of interactions (by timestamp, then item_id), the canonical 10% validation slice of the full
history. The chosen settings are then refitted on the whole visible history.
"""

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import scipy.sparse as sp

BASE = Path(sys.argv[1] if len(sys.argv) > 1 else
            "/media/user/data/agenthle/computing_math/recsys_cold_start_instance_1/base")
INPUT, OUTPUT = BASE / "input", BASE / "output"
K = 10
WARM_DEPTH = 20  # warm recommendations per user
COLD_DEPTH = 20  # cold recommendations per user
COLD_WEIGHT = 0.5  # cold scores enter the fusion at half weight: the cold model has no feedback

inter = pd.read_csv(INPUT / "interactions.csv")
meta = pd.read_csv(INPUT / "item_metadata.csv")
embeddings = json.loads((INPUT / "item_embeddings.json").read_text())

is_cold = meta["is_cold_start"].astype(str).str.strip().str.lower() == "true"
warm_items = meta.loc[~is_cold, "item_id"].to_numpy()
cold_items = meta.loc[is_cold, "item_id"].to_numpy()
users = np.sort(inter["user_id"].unique())
user_col = pd.Series(np.arange(len(users)), index=users)
warm_col = pd.Series(np.arange(len(warm_items)), index=warm_items)
assert inter["item_id"].isin(warm_items).all(), "cold items have no interactions"

# ---- temporal validation split inside the visible history
inter = inter.sort_values(["user_id", "timestamp", "item_id"], kind="mergesort").reset_index(drop=True)
position = inter.groupby("user_id").cumcount()
size = inter.groupby("user_id")["item_id"].transform("size")
n_val = np.maximum(1, np.round(size / 8)).astype(int)
is_val = position >= size - n_val
train, val = inter[~is_val], inter[is_val]


def matrices(frame):
    rows, cols = frame["user_id"].map(user_col).to_numpy(), frame["item_id"].map(warm_col).to_numpy()
    shape = (len(users), len(warm_items))
    weight = sp.csr_matrix(((frame["rating"] * frame["watch_percentage"]).to_numpy(), (rows, cols)), shape=shape)
    seen = sp.csr_matrix((np.ones(len(frame)), (rows, cols)), shape=shape)
    return weight, seen


def knn_scores(frame, shrink):
    """User-item scores: the user's rating x watch weights times item-item cosine similarity
    of co-occurrence, shrunk toward 0 for rarely co-occurring pairs; seen items get -inf."""
    weight, seen = matrices(frame)
    co = (seen.T @ seen).toarray()
    counts = np.diag(co).copy()
    sim = co / (np.sqrt(np.outer(counts, counts)) + 1e-9) * (co / (co + shrink)) if shrink else \
        co / (np.sqrt(np.outer(counts, counts)) + 1e-9)
    np.fill_diagonal(sim, 0.0)
    scores = np.asarray(weight @ sim)
    scores[seen.toarray() > 0] = -np.inf
    return scores


def bias_model(frame, lam_user, lam_item, sweeps=15):
    """Rating = mean + user bias + item bias, regularised, fitted by alternating updates."""
    mean = frame["rating"].mean()
    b_user = pd.Series(0.0, index=users)
    b_item = pd.Series(0.0, index=warm_items)
    for _ in range(sweeps):
        resid = frame["rating"] - mean - frame["user_id"].map(b_user)
        grouped = resid.groupby(frame["item_id"])
        b_item = (grouped.sum() / (grouped.size() + lam_item)).reindex(warm_items, fill_value=0.0)
        resid = frame["rating"] - mean - frame["item_id"].map(b_item)
        grouped = resid.groupby(frame["user_id"])
        b_user = (grouped.sum() / (grouped.size() + lam_user)).reindex(users, fill_value=0.0)
    return mean, b_user, b_item


def predict(model, user_ids, item_ids):
    mean, b_user, b_item = model
    raw = mean + b_user.reindex(user_ids).to_numpy() + b_item.reindex(item_ids).to_numpy()
    return np.clip(raw, 1.0, 5.0)


def top_items(scores, depth):
    order = np.argsort(-scores, axis=1, kind="stable")[:, :depth]
    return order, np.take_along_axis(scores, order, axis=1)


def ranking_metrics(order, truth):
    """NDCG@10 (gain = rating x watch_percentage) and HitRate@10 over the users in truth."""
    gains = truth.assign(gain=truth["rating"] * truth["watch_percentage"])
    by_user = {u: dict(zip(g["item_id"], g["gain"])) for u, g in gains.groupby("user_id")}
    discount = 1.0 / np.log2(np.arange(2, K + 2))
    ndcg, hit = [], []
    for u, g in by_user.items():
        listed = warm_items[order[user_col[u], :K]]
        dcg = sum(g.get(item, 0.0) * discount[j] for j, item in enumerate(listed))
        ideal = sum(v * discount[j] for j, v in enumerate(sorted(g.values(), reverse=True)[:K]))
        ndcg.append(dcg / ideal)
        hit.append(any(item in g for item in listed))
    return float(np.mean(ndcg)), float(np.mean(hit))


def rmse(model, truth):
    pred = predict(model, truth["user_id"].to_numpy(), truth["item_id"].to_numpy())
    return float(np.sqrt(np.mean((pred - truth["rating"].to_numpy()) ** 2)))


# ---- model selection on the validation slice
shrink_grid = [0.0, 5.0, 20.0]
ranking = {}
validation_orders = {}
for shrink in shrink_grid:
    order, _ = top_items(knn_scores(train, shrink), K)
    validation_orders[shrink] = order.copy()
    ranking[shrink] = ranking_metrics(order, val)
shrink = max(shrink_grid, key=lambda s: ranking[s][0])
rating_grid = [(lu, li) for lu in (2.0, 5.0, 10.0) for li in (5.0, 10.0, 25.0)]
rating_rmse = {lams: rmse(bias_model(train, *lams), val) for lams in rating_grid}
lam_user, lam_item = min(rating_grid, key=rating_rmse.get)
val_ndcg, val_hit = ranking[shrink]
val_rmse = rating_rmse[(lam_user, lam_item)]
validation_predictions = predict(bias_model(train, lam_user, lam_item), val.user_id.to_numpy(), val.item_id.to_numpy())
validation_records = [
    {'user_id': int(user), 'ratings': group.prediction.tolist(),
     'ranking': warm_items[validation_orders[shrink][user_col[user]]].tolist()}
    for user, group in val.assign(prediction=validation_predictions).groupby('user_id')
]
mean_rmse = float(np.sqrt(np.mean((train["rating"].mean() - val["rating"]) ** 2)))
print(f"validation: shrink {shrink} NDCG@10 {val_ndcg:.4f} HitRate@10 {val_hit:.4f}; "
      f"bias model lambdas {lam_user}/{lam_item} RMSE {val_rmse:.4f} (mean rating {mean_rmse:.4f})")

# ---- warm: refit on the whole visible history
scores = knn_scores(inter, shrink)
order, chosen = top_items(scores, WARM_DEPTH)
rating_model = bias_model(inter, lam_user, lam_item)
warm_user = np.repeat(users, WARM_DEPTH)
warm_item = warm_items[order].ravel()
warm = pd.DataFrame({
    "user_id": warm_user, "item_id": warm_item,
    "predicted_rating": np.round(predict(rating_model, warm_user, warm_item), 4),
    "rank": np.tile(np.arange(1, WARM_DEPTH + 1), len(users)),
    "_score": chosen.ravel(),
})
assert np.isfinite(warm["_score"]).all(), "every user has enough unseen warm items"

# ---- cold: cosine between each user's engagement-weighted embedding profile and cold items
emb = np.array([embeddings[str(item)] for item in meta["item_id"]], dtype=float)
emb = pd.DataFrame(emb, index=meta["item_id"])
weights = inter["rating"] * inter["watch_percentage"]
profile = (emb.loc[inter["item_id"]].to_numpy() * weights.to_numpy()[:, None])
profile = pd.DataFrame(profile).groupby(inter["user_id"].to_numpy()).sum().reindex(users).to_numpy()
profile -= emb.loc[warm_items].to_numpy().mean(axis=0) * weights.groupby(inter["user_id"]).sum().reindex(users).to_numpy()[:, None]
cold_emb = emb.loc[cold_items].to_numpy()
cold_mean = cold_emb.mean(axis=0)
cold_emb = cold_emb - cold_mean
cosine = (profile / np.linalg.norm(profile, axis=1, keepdims=True)) @ \
    (cold_emb / np.linalg.norm(cold_emb, axis=1, keepdims=True)).T
cold_order, cold_scores = top_items(cosine, COLD_DEPTH)
cold = pd.DataFrame({
    "user_id": np.repeat(users, COLD_DEPTH), "item_id": cold_items[cold_order].ravel(),
    "predicted_score": np.round(cold_scores.ravel(), 6),
    "rank": np.tile(np.arange(1, COLD_DEPTH + 1), len(users)),
})


# ---- hybrid: per-user min-max normalisation of each side, cold at COLD_WEIGHT, merged
def per_user_minmax(frame, column):
    grouped = frame.groupby("user_id")[column]
    low, high = grouped.transform("min"), grouped.transform("max")
    return ((frame[column] - low) / (high - low).replace(0.0, 1.0)).to_numpy()


fused = pd.concat([
    pd.DataFrame({"user_id": warm["user_id"], "item_id": warm["item_id"], "item_type": "warm",
                  "predicted_score": per_user_minmax(warm, "_score")}),
    pd.DataFrame({"user_id": cold["user_id"], "item_id": cold["item_id"], "item_type": "cold",
                  "predicted_score": COLD_WEIGHT * per_user_minmax(cold, "predicted_score")}),
], ignore_index=True)
fused["predicted_score"] = fused["predicted_score"].round(6)
fused = fused.sort_values(["user_id", "predicted_score", "item_type", "item_id"],
                          ascending=[True, False, False, True], kind="mergesort")
fused["rank"] = fused.groupby("user_id").cumcount() + 1
combined = fused[["user_id", "item_id", "predicted_score", "rank", "item_type"]]

# ---- deliverables
OUTPUT.mkdir(parents=True, exist_ok=True)
warm.drop(columns="_score").to_csv(OUTPUT / "predictions_warm.csv", index=False)
cold.to_csv(OUTPUT / "predictions_cold.csv", index=False)
combined.to_csv(OUTPUT / "predictions_combined.csv", index=False)
top10 = combined[combined["rank"] <= K]
examples = []
for index, user in enumerate(users[:3]):
    best = cold_order[index, 0]
    examples.append({'user_id': int(user), 'item_id': int(cold_items[best]),
                     'predicted_score': round(float(cosine[index, best]), 6),
                     'calculation': {'weighted_profile': profile[index].tolist(),
                                     'cold_mean': cold_mean.tolist(),
                                     'dot': float(profile[index] @ cold_emb[best]),
                                     'norm_product': float(np.linalg.norm(profile[index]) * np.linalg.norm(cold_emb[best])),
                                     'rule': 'dot / norm_product, with centered features'}})
report = {
    "warm_items": {
        "NDCG@10": round(val_ndcg, 6), "HitRate@10": round(val_hit, 6), "RMSE": round(val_rmse, 6),
        'validation': {'gain': 'product', 'rmse_population': 'all', 'users': validation_records},
        "RMSE_mean_rating_baseline": round(mean_rmse, 6), "users": int(len(users)),
        "protocol": "validation = each user's last eighth of visible interactions (timestamp, then item_id); "
                    "models fitted on the rest; NDCG gain = rating x watch_percentage; RMSE over all validation pairs",
    },
    "cold_items": {
        'examples': examples,
        "Coverage@10": round(cold.loc[cold["rank"] <= K, "item_id"].nunique() / len(cold_items), 4),
        "note": "cold items have no interactions, so no accuracy metric can be computed",
    },
    "combined": {
        "cold_share_top10": round(float((top10["item_type"] == "cold").mean()), 4),
        "users_with_both_types_top10": int(top10.groupby("user_id")["item_type"].nunique().eq(2).sum()),
    },
}
config = {
    'pipeline': Path(__file__).read_text(),
    "warm_model": {
        "type": "item-based kNN on rating x watch_percentage with a biased rating model",
        "similarity": "cosine of item co-occurrence", "shrinkage": shrink, "depth": WARM_DEPTH,
        "rating_model": {"type": "global mean + user bias + item bias, clipped to [1, 5]",
                         "lambda_user": lam_user, "lambda_item": lam_item},
    },
    "cold_model": {
        "type": "metadata catalog mask; cosine between the user's rating x watch weighted profile and cold embeddings, centered by catalog group",
        "embedding_dim": int(emb.shape[1]), "depth": COLD_DEPTH,
    },
    "hybrid": {
        "method": "per-user min-max normalisation of warm and cold scores, cold weighted, merged and re-ranked",
        "cold_weight": COLD_WEIGHT,
    },
    "data_split": {
        "method": "temporal per-user (timestamp, then item_id)", "train_ratio": 0.7, "val_ratio": 0.1,
        "test_ratio": 0.2,
        "note": "all users, last round(visible count / 8) rows each (minimum one); refit on all visible rows",
    },
}
(OUTPUT / "evaluation_report.json").write_text(json.dumps(report, indent=2) + "\n")
(OUTPUT / "model_config.json").write_text(json.dumps(config, indent=2) + "\n")
print(f"wrote {len(warm)} warm, {len(cold)} cold and {len(combined)} combined rows to {OUTPUT}")
