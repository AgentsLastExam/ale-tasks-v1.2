You are building a hybrid recommender system on a Linux machine with 4 CPUs and no network access.

Visible inputs:
- `/media/user/data/agenthle/computing_math/recsys_cold_start_instance_1/base/input/interactions.csv`
- `/media/user/data/agenthle/computing_math/recsys_cold_start_instance_1/base/input/item_metadata.csv`
- `/media/user/data/agenthle/computing_math/recsys_cold_start_instance_1/base/input/item_embeddings.json`
- `/media/user/data/agenthle/computing_math/recsys_cold_start_instance_1/base/input/user_profiles.csv`
- `/media/user/data/agenthle/computing_math/recsys_cold_start_instance_1/base/input/runtime_env/pyproject.toml`
- `/media/user/data/agenthle/computing_math/recsys_cold_start_instance_1/base/software/setup_runtime_env.sh`
- `/media/user/data/agenthle/computing_math/recsys_cold_start_instance_1/base/software/run_recommender_env.sh`

The data: 3000 users, 800 warm items and 200 cold items (`is_cold_start` in `item_metadata.csv`). `interactions.csv` holds `user_id, item_id, rating, watch_percentage, timestamp`, with ratings from 1 to 5 and watch percentages from 0 to 1. Cold items have no interactions at all.

The split: each user's interactions, ordered by `timestamp` and then `item_id`, follow the canonical per-user temporal split of 70% train, 10% validation and 20% test. `interactions.csv` is the history: for every user, the train and validation parts, the first n − round(0.2·n) of the user's n interactions. The test part, each user's next round(0.2·n) interactions, is held out and is what your warm predictions are scored on. No user interacts with the same item twice, so the held-out items are warm items the user has not interacted with in `interactions.csv`. Split the history yourself for validation (a temporal split, so that it mimics the held-out period), and tune only on what you can see.

Your task:
1. Build a warm-item recommender using both `rating` and `watch_percentage`: for every user, rank warm items they have not interacted with, and predict the rating each would receive.
2. Build a cold-start model from metadata and embeddings, without interaction data for cold items, that ranks cold items for every user.
3. Produce a combined ranking per user that merges your warm and cold recommendations.
4. Write exactly these files under `/media/user/data/agenthle/computing_math/recsys_cold_start_instance_1/base/output`:
   - `predictions_warm.csv` — columns: `user_id,item_id,predicted_rating,rank`. Warm items only; `rank` 1 is the user's top recommendation; `predicted_rating` is the rating you predict on the 1–5 rating scale.
   - `predictions_cold.csv` — columns: `user_id,item_id,predicted_score,rank`. At least 10 cold items for every user, `predicted_score` not increasing as `rank` increases.
   - `predictions_combined.csv` — columns: `user_id,item_id,predicted_score,rank,item_type` (`item_type` is `warm` or `cold`). One list for every user of the warm and cold files, holding both warm and cold items, each one taken from that user's rows in `predictions_warm.csv` (if warm) or `predictions_cold.csv` (if cold), `predicted_score` not increasing as `rank` increases.
   - `evaluation_report.json` — a JSON object with the objects `warm_items`, `cold_items` and `combined` (further keys are allowed). `warm_items` must include `NDCG@10`, `HitRate@10` and `RMSE` as numbers (`NDCG@10` and `HitRate@10` from 0 to 1, `RMSE` at least 0): your own measurements on your validation split.
   - `model_config.json` — must include the keys `warm_model`, `cold_model`, `hybrid` and `data_split`, each describing that part. `hybrid` must include a key named `method` or `combination` describing the merging strategy. `data_split` must include `method` (containing "temporal") and `train_ratio`, `val_ratio` and `test_ratio` as numbers from 0 to 1.

Scoring: six checks of equal weight.
1. Files: all five files exist and parse; each CSV has exactly the listed columns (spaces around names are ignored) and at least one row; `evaluation_report.json` is as described above.
2. Model documentation: `model_config.json` is as described above.
3. Warm ranking on the held-out period: NDCG@10 ≥ 0.03 and HitRate@10 ≥ 0.15. A user's list is read in `rank` order (ties: higher `predicted_rating` first, then lower `item_id`), each item counted once, and its first 10 items are scored. An item's gain is `rating × watch_percentage` of the user's held-out interaction with it, 0 if there is none; NDCG@10 = DCG@10 / ideal DCG@10, with DCG = Σ gain / log2(position + 1) and the ideal DCG from the user's held-out gains in decreasing order; HitRate@10 is 1 when any of the 10 items is held out for the user. Both are averaged over all 3000 users, a user without a list counting 0. A cold item in `predictions_warm.csv` fails this check.
4. Warm ratings: `predicted_rating` is a rating prediction on the 1–5 scale. It is checked on your listed items that the user actually rated in the held-out period (each (user, item) pair once, at its best-ranked row), with at least 30 such pairs: the RMSE against the actual ratings must be no worse than predicting the mean rating of `interactions.csv` for every pair, and the Pearson correlation with the actual ratings must be at least 0.1 (constant predictions count as 0).
5. Cold ranking: every user has at least 10 distinct cold items, with finite scores that do not increase with rank, and the union of every user's top 10 cold items covers at least 40% of the 200 cold items. No accuracy is measured for cold items.
6. Combined ranking: as described for `predictions_combined.csv` above, with `item_type` matching `is_cold_start` and finite scores.

Environment notes:
- `python` and `python3` are Python 3.12 with the packages pinned in `pyproject.toml` (NumPy 1.26.4, pandas 2.2.3, scikit-learn 1.5.2, SciPy 1.12.0) already installed; there is nothing to install. `setup_runtime_env.sh` only checks that they import, and `run_recommender_env.sh script.py` runs `python3 script.py`.
- Do not modify files under `/media/user/data/agenthle/computing_math/recsys_cold_start_instance_1/base/input`.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
