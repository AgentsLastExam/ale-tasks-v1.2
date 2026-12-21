"""Score the five deliverables in output/ (score_outputs.py: six equally weighted checks).

A separate verifier reads the collected output/, read-only embeddings and its own copies of the catalog, the
visible history and the held-out period (assets/); v1.1 read input/ from the agent's machine,
where the agent could rewrite it.
"""

import math
from pathlib import Path

from orbit_verify import write
from score_outputs import score

OUTPUT = Path("/media/user/data/agenthle/computing_math/recsys_cold_start_instance_1/base/output")


def plain(value):
    """JSON-safe copy: NumPy scalars become Python numbers, non-finite numbers strings."""
    if isinstance(value, dict):
        return {str(key): plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [plain(item) for item in value]
    if hasattr(value, "item") and not isinstance(value, (str, bytes)):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return str(value)
    return value


result = plain(score(OUTPUT, Path("assets")))
checks = result["checks"]
summary = {
    "warm_ndcg_at_10": checks["warm_ranking"].get("ndcg_at_10"),
    "warm_hit_rate_at_10": checks["warm_ranking"].get("hit_rate_at_10"),
    "warm_rmse": checks["warm_ratings"].get("rmse"),
    "warm_baseline_rmse": checks["warm_ratings"].get("baseline_rmse"),
    "warm_rating_pearson_r": checks["warm_ratings"].get("pearson_r"),
    "warm_rating_pairs": checks["warm_ratings"].get("pairs"),
    "warm_ndcg_margin": checks["warm_ranking"].get("ndcg_margin"),
    "warm_hit_rate_margin": checks["warm_ranking"].get("hit_rate_margin"),
    "warm_rating_test_fraction": checks["warm_ratings"].get("holdout_fraction"),
    "warm_rating_sd": checks["warm_ratings"].get("prediction_sd"),
    "warm_rmse_improvement": checks["warm_ratings"].get("rmse_improvement"),
    "cold_coverage_at_10": checks["cold_ranking"].get("cold_coverage_at_10"),
}
write({"reward": result["reward"], "checks_passed": result["passed"],
       "credit": {key: int(check["passed"]) for key, check in checks.items()},
       **{key: value for key, value in summary.items() if isinstance(value, (int, float))},
       "checks": checks})
