"""Score a climate_prediction output directory: v1.1's verify_climate.py, recalibrated.

v1.1's structure and weights stay: the six required files, the array shapes and now the content
of the three preprocessing tensors are gates, then 0.05 for the CSV, 0.10 for each of four
error thresholds and 0.55 for skill. Every error is against member 0's own SSP245 fields
(CESM2 ssp245 r10i1p1f1, months 901-1020, processed as data.zarr is;
assets/truth/make_truth.py), in K and mm/day:

- monthly RMSE of tas and of pr over all 120 x 48 x 72 values;
- mean-map RMSE: the RMSE between the 120-month mean maps (48 x 72), the forced signal.

The thresholds sit where a perfect emulator passes: another member of the same model
(r11i1p1f1, r4i1p1f1) is a sample of exactly the climate a perfect emulator predicts, and it
misses member 0 by 1.98-2.01 K and 2.28 mm/day monthly (internal variability) and by
0.32-0.39 K and 0.21-0.26 mm/day on the mean map. Monthly: tas <= 2.3 K, pr <= 2.6 mm/day,
about 1.15 times the larger of the two members' errors. Mean map: tas <= 0.7 K, midway
between those members (0.354 K on average) and the no-forcing climatology (1.022 K); pr
<= 0.3 mm/day, 1.15 times r4i1p1f1's 0.257.

Skill (0.55) replaces v1.1's 1 - RMSE / RMSE(constant training mean), which a seasonal
climatology with no forcing passed at 0.65. It is the tas mean-map error placed between the
no-forcing baseline and the noise floor,

    skill = clip((E_clim - E) / (E_clim - E_floor), 0, 1),

with E the prediction's tas mean-map RMSE, E_clim that of the calendar-month climatology of
member 0 over the three training scenarios (assets/train_climatology_member0.npy), and
E_floor the mean of r11i1p1f1's and r4i1p1f1's. pr has no skill term: a single other member
misses member 0's pr mean map by 0.21-0.26 mm/day, no less than the no-forcing climatology
(0.242), so a skill anchored at another member's error has no range. Forced-response
estimates do come closer (0.18-0.20), but that margin is narrow and noisy.

A prediction with any NaN or infinite value earns no accuracy component (v1.1's
min(1.0, nan) gave NaN the whole skill share). The CSV earns its 0.05 when it has the columns
ID and Prediction (others are ignored, as in v1.1), exactly 829,440 rows whose IDs follow
output_contract.json's template and order, and values equal to test_predictions.npy within
1e-5 relative or absolute (a float32 array written to six decimals from float64 values
passes).

The three tensors are intermediate files that steps 3-8 of the instruction define, so their
content is a gate like their shapes (any dtype). Each channel is compared, cell by cell, with
the raw data it must hold (assets/tensors, made from data.zarr by make_tensors.py): CO2, SO2,
CH4, BC and rsdt of ssp126, ssp370 and ssp585 over all 1021 months for train_inputs, member
0's tas and pr for train_outputs, and ssp245's months 901-1020 for test_inputs. Raw values
and any normalization that is affine per channel or per grid cell (z-scores, min-max, unit
changes) are accepted, so the check fits, per cell, the expected values as an affine
function of the tensor's and measures what that function leaves unexplained:

    U = sqrt(sum over cells of residual variance / sum over cells of expected variance),

pooled over the cells where the expected channel varies: a standard deviation over the rows
above 1e-6 of the channel's largest. SO2 and BC are constant zero in 497 cells and vary by less
than that in 28 and 99 more (numerical noise of 1e-26 to 1e-16 carrying 1e-12 of the variance,
where statistics computed in float32 underflow and a z-score turns into NaN); whatever a tensor
holds in those cells is ignored. U is 0 for any per-cell affine transform of the expected
channel and 1 for a constant or unrelated one; a NaN or infinite value in a checked cell fails.
test_inputs must follow the transform fitted on train_inputs, so its error is measured through
that fit, against the same pooled training variance: that is how "fit normalization on the
training split only" is checked (statistics of training plus test pass too, since the transform
is the same for both; test-window statistics do not). The training rows may come in any of 12
orders, scenario blocks of 1021 months in any scenario order or months outermost with the
scenarios in any order inside, the same for inputs and outputs.

Limits: U <= 0.25 for every input channel (train and test) and U <= 0.05 for the two output
channels, set from the three model runs and constructed variants. Accepted: raw float32 or
float64, per-channel and per-cell z-scores (also in float32 without an epsilon, NaN in the
ignored cells), min-max and statistics of training plus test (U < 1e-7), float16 z-scores (U <=
7e-4), float16 raw outputs (tas 0.010), SO2 and BC interpolated linearly onto y/x instead of
renamed (U 0.020-0.032; 0.059-0.12 when the last column, beyond the source grid, is filled with
zeros), reordered scenario blocks. Rejected: zero or random tensors (U 1.0), another member's or
the 3-member mean's tas (0.30, 0.18) or pr (0.83, 0.57), outputs shifted by one month (0.56),
test inputs from ssp245 months 900-1019 (rsdt 0.56), 0-119 (CO2 1.47), from ssp126, ssp370 or
ssp585 (CO2 0.88-2.32), or z-scored with test-window statistics (CO2 1.06), CO2 and CH4 swapped
(0.75), raw float16 inputs (SO2 and BC underflow to 0, U 1.0), and log1p of pr in train_outputs
(0.33, not affine).
"""

import csv
import itertools
import json
import math
from pathlib import Path

import numpy as np

REQUIRED = (
    "processed/train_inputs.npy",
    "processed/train_outputs.npy",
    "processed/test_inputs.npy",
    "processed/metadata.json",
    "processed/test_predictions.npy",
    "submissions/kaggle_submission.csv",
)
SHAPES = {
    "processed/train_inputs.npy": (3063, 5, 48, 72),
    "processed/train_outputs.npy": (3063, 2, 48, 72),
    "processed/test_inputs.npy": (120, 5, 48, 72),
    "processed/test_predictions.npy": (120, 2, 48, 72),
}
VARIABLES = ("tas", "pr")
INPUT_VARS = ("CO2", "SO2", "CH4", "BC", "rsdt")
TRAIN_SSPS = ("ssp126", "ssp370", "ssp585")
MONTHS = 1021
CELLS = 48 * 72
TENSOR_LIMITS = {"inputs": 0.25, "outputs": 0.05}
TEST_CALENDAR_MONTHS = [(1 + k) % 12 + 1 for k in range(120)]  # 2090-02 .. 2100-01
THRESHOLDS = {"tas_rmse": 2.3, "pr_rmse": 2.6, "tas_mean_map_rmse": 0.7, "pr_mean_map_rmse": 0.3}
WEIGHTS = {"csv": 0.05, "tas_rmse": 0.10, "tas_mean_map_rmse": 0.10, "pr_rmse": 0.10,
           "pr_mean_map_rmse": 0.10, "skill": 0.55}
CSV_ROWS = 120 * 2 * 48 * 72


def _rmse(a, b) -> float:
    return float(np.sqrt(np.mean((a - b) ** 2)))


def _mean_map_rmse(a, b) -> float:
    return _rmse(a.mean(axis=0), b.mean(axis=0))


def _load_array(path: Path):
    """The .npy array (memory-mapped), or None when it is not a plain numeric .npy array."""
    try:
        arr = np.load(path, mmap_mode="r", allow_pickle=False)
    except Exception:  # noqa: BLE001 - any unreadable file fails its gate
        return None
    if not isinstance(arr, np.ndarray) or arr.dtype.kind not in "biuf":
        return None
    return arr


# ---------------------------------------------------------------------------- tensor content

def _row_orders() -> dict[str, np.ndarray]:
    """Accepted orders of the 3063 training rows, as indices into scenario blocks ssp126, ssp370, ssp585."""
    orders = {}
    for perm in itertools.permutations(range(3)):
        names = ", ".join(TRAIN_SSPS[p] for p in perm)
        orders[f"scenario blocks {names}"] = np.concatenate([p * MONTHS + np.arange(MONTHS) for p in perm])
        orders[f"months, then scenarios {names}"] = (np.arange(MONTHS)[:, None] + MONTHS * np.array(perm)).reshape(-1)
    return orders


ROW_ORDERS = _row_orders()


def _expected(tensors: Path, split: str, var: str) -> np.ndarray:
    """(samples, cells) float64; training rows in scenario blocks ssp126, ssp370, ssp585."""
    arr = np.load(tensors / f"{split}_{var}.npy").astype(np.float64)
    if split == "train":
        arr = arr.reshape(len(TRAIN_SSPS) * MONTHS, *arr.shape[2:])
    if arr.ndim == 1:  # CO2 and CH4: one value per month, broadcast over the grid
        arr = np.broadcast_to(arr[:, None], (arr.shape[0], CELLS))
    return arr.reshape(arr.shape[0], CELLS)


def _channel(arr, c: int) -> np.ndarray:
    return np.asarray(arr[:, c], dtype=np.float64).reshape(arr.shape[0], CELLS)


def _fit(agent: np.ndarray, expected: np.ndarray):
    """Per cell least squares expected ~ alpha * agent + beta.

    (U, fit): U as in the module docstring, or None when agent has a non-finite value in a
    cell where expected varies; fit = (cells, alpha, beta, pooled expected variance)."""
    with np.errstate(all="ignore"):
        mean_e = expected.mean(0)
        dev_e = expected - mean_e
        var_e = np.mean(dev_e * dev_e, 0)
        cells = var_e > 1e-12 * var_e.max()
        a = agent[:, cells]
        if not np.isfinite(a).all():
            return None, None
        dev_e = dev_e[:, cells]
        mean_a = a.mean(0)
        dev_a = a - mean_a
        var_a = np.mean(dev_a * dev_a, 0)
        alpha = np.where(var_a > 0, np.mean(dev_a * dev_e, 0) / var_a, 0.0)
        alpha = np.where(np.isfinite(alpha), alpha, 0.0)
        resid = dev_e - alpha * dev_a
        pooled = float(var_e[cells].sum())
        u = float(np.sqrt(np.mean(resid * resid, 0).sum() / pooled))
        beta = mean_e[cells] - alpha * mean_a
    return (u if math.isfinite(u) else math.inf), (cells, alpha, beta, pooled)


def _apply(agent: np.ndarray, expected: np.ndarray, fit) -> float | None:
    """U of the test rows through the training fit, against the pooled training variance."""
    cells, alpha, beta, pooled = fit
    a = agent[:, cells]
    if not np.isfinite(a).all():
        return None
    with np.errstate(all="ignore"):
        err = alpha * a + beta - expected[:, cells]
        u = float(np.sqrt(np.mean(np.sum(err * err, 1)) / pooled))
    return u if math.isfinite(u) else math.inf


def _row_order(train_inputs, train_outputs, tensors: Path) -> str:
    """The accepted row order that fits tas and CO2 best, judged on every 17th cell."""
    sub = np.arange(0, CELLS, 17)
    pairs = [(_channel(train_outputs, 0)[:, sub], _expected(tensors, "train", "tas")[:, sub]),
             (_channel(train_inputs, 0)[:, sub], _expected(tensors, "train", "CO2")[:, sub])]
    best, best_cost = None, math.inf
    for name, rows in ROW_ORDERS.items():
        cost = 0.0
        for agent, expected in pairs:
            u, _ = _fit(agent, expected[rows])
            cost += 4.0 if u is None else min(u, 2.0) ** 2
        if cost < best_cost:
            best, best_cost = name, cost
    return best


def _u(value) -> float | str | None:
    return value if value is None else (round(value, 5) if math.isfinite(value) else "inf")


def check_tensors(arrays: dict, tensors: Path) -> tuple[bool, dict]:
    """The content gate of the three preprocessing tensors (module docstring)."""
    tin, tout, tst = (arrays[f"processed/{n}.npy"] for n in ("train_inputs", "train_outputs", "test_inputs"))
    order = _row_order(tin, tout, tensors)
    rows = ROW_ORDERS[order]
    report = {"row_order": order, "limits": TENSOR_LIMITS,
              "train_inputs": {}, "test_inputs": {}, "train_outputs": {}}
    failures = []
    for c, var in enumerate(INPUT_VARS):
        u, fit = _fit(_channel(tin, c), _expected(tensors, "train", var)[rows])
        u_test = None if fit is None else _apply(_channel(tst, c), _expected(tensors, "test", var), fit)
        report["train_inputs"][var] = _u(u)
        report["test_inputs"][var] = _u(u_test)
        for name, value in (("train_inputs", u), ("test_inputs", u_test)):
            if value is None:
                failures.append(f"{name} {var}: NaN or infinite values")
            elif value > TENSOR_LIMITS["inputs"]:
                failures.append(f"{name} {var}: U {_u(value)} > {TENSOR_LIMITS['inputs']}")
            if fit is None:
                break
    for c, var in enumerate(VARIABLES):
        u, _ = _fit(_channel(tout, c), _expected(tensors, "train", var)[rows])
        report["train_outputs"][var] = _u(u)
        if u is None:
            failures.append(f"train_outputs {var}: NaN or infinite values")
        elif u > TENSOR_LIMITS["outputs"]:
            failures.append(f"train_outputs {var}: U {_u(u)} > {TENSOR_LIMITS['outputs']}")
    report["failures"] = failures
    return not failures, report


# ---------------------------------------------------------------------------- CSV

def expected_ids(y, x) -> list[str]:
    return [f"t{t:03d}_{var}_{lat:.2f}_{lon:.2f}"
            for t in range(120) for var in VARIABLES for lat in y for lon in x]


def check_csv(path: Path, preds: np.ndarray, y, x) -> tuple[bool, str]:
    try:
        with open(path, newline="", encoding="utf-8-sig") as f:
            rows = csv.reader(f)
            header = [h.strip() for h in next(rows)]
            if "ID" not in header or "Prediction" not in header:
                return False, f"columns {header[:5]}: ID and Prediction required"
            i_id, i_pred = header.index("ID"), header.index("Prediction")
            ids, values = [], []
            for row in rows:
                if not row or all(not c.strip() for c in row):
                    continue
                if len(row) <= max(i_id, i_pred):
                    return False, f"row {len(ids) + 1} has {len(row)} fields"
                ids.append(row[i_id].strip())
                values.append(row[i_pred].strip())
    except Exception as exc:  # noqa: BLE001 - an unreadable CSV earns nothing
        return False, f"unreadable: {type(exc).__name__}: {exc}"[:300]
    if len(ids) != CSV_ROWS:
        return False, f"{len(ids)} rows, {CSV_ROWS} required"
    want = expected_ids(y, x)
    for k, (got, exp) in enumerate(zip(ids, want)):
        if got != exp:
            return False, f"row {k + 1}: ID {got[:40]!r}, expected {exp!r}"
    try:
        vals = np.array(values, dtype=np.float64)
    except ValueError as exc:
        return False, f"non-numeric Prediction: {str(exc)[:120]}"
    flat = np.asarray(preds, dtype=np.float64).reshape(-1)
    ok = np.isfinite(vals) & np.isclose(vals, flat, rtol=1e-5, atol=1e-5)
    if not ok.all():
        k = int(np.argmin(ok))
        return False, f"row {k + 1} ({want[k]}): Prediction {values[k][:20]}, test_predictions.npy {float(flat[k]):.6f}"
    return True, "ok"


# ---------------------------------------------------------------------------- score

def reference(assets: Path) -> dict:
    """Truth, the two other members and the no-forcing baseline, with E_clim and E_floor (tas)."""
    truth = np.load(assets / "ssp245_test_r10i1p1f1.npy").astype(np.float64)
    others = [np.load(assets / f"ssp245_test_{m}.npy").astype(np.float64) for m in ("r11i1p1f1", "r4i1p1f1")]
    clim = np.load(assets / "train_climatology_member0.npy").astype(np.float64)
    baseline = clim[[m - 1 for m in TEST_CALENDAR_MONTHS]]
    grid = json.loads((assets / "grid.json").read_text())
    return {
        "truth": truth,
        "y": grid["y"],
        "x": grid["x"],
        "e_clim": _mean_map_rmse(baseline[:, 0], truth[:, 0]),
        "e_floor": float(np.mean([_mean_map_rmse(o[:, 0], truth[:, 0]) for o in others])),
    }


def score(output_dir: Path, assets: Path) -> tuple[float, dict]:
    """(reward, report) for an output directory; the report holds only JSON-safe values."""
    missing = [rel for rel in REQUIRED if not (output_dir / rel).is_file()]
    if missing:
        return 0.0, {"error": f"missing required files: {missing}"}
    arrays = {}
    for rel, shape in SHAPES.items():
        arr = _load_array(output_dir / rel)
        if arr is None:
            return 0.0, {"error": f"{rel}: not a numeric .npy array"}
        if tuple(arr.shape) != shape:
            return 0.0, {"error": f"{rel}: shape {list(arr.shape)}, expected {list(shape)}"}
        arrays[rel] = arr
    tensors_ok, tensors_report = check_tensors(arrays, assets / "tensors")
    if not tensors_ok:
        return 0.0, {"error": "the preprocessing tensors do not hold the data steps 3-8 define: "
                              + "; ".join(tensors_report["failures"]), "tensors": tensors_report}
    preds = np.array(arrays["processed/test_predictions.npy"], dtype=np.float64)
    ref = reference(assets)
    truth = ref["truth"]

    report: dict = {"tensors": tensors_report, "e_clim_tas_mean_map": round(ref["e_clim"], 4),
                    "e_floor_tas_mean_map": round(ref["e_floor"], 4), "thresholds": THRESHOLDS}
    parts = {}
    csv_ok, csv_detail = check_csv(output_dir / "submissions/kaggle_submission.csv", preds, ref["y"], ref["x"])
    parts["csv"] = WEIGHTS["csv"] if csv_ok else 0.0
    report["csv"] = csv_detail

    finite = bool(np.isfinite(preds).all())
    report["predictions_finite"] = finite
    if finite:
        metrics = {}
        for v, var in enumerate(VARIABLES):
            metrics[f"{var}_rmse"] = _rmse(preds[:, v], truth[:, v])
            metrics[f"{var}_mean_map_rmse"] = _mean_map_rmse(preds[:, v], truth[:, v])
        for key, limit in THRESHOLDS.items():
            parts[key] = WEIGHTS[key] if metrics[key] <= limit else 0.0
        skill = (ref["e_clim"] - metrics["tas_mean_map_rmse"]) / (ref["e_clim"] - ref["e_floor"])
        skill = min(1.0, max(0.0, skill)) if math.isfinite(skill) else 0.0
        parts["skill"] = WEIGHTS["skill"] * skill
        # finite inputs can still overflow to inf (values near 1e200): JSON cannot hold it
        report["metrics"] = {k: round(val, 4) if math.isfinite(val) else str(val) for k, val in metrics.items()}
        report["skill"] = round(skill, 4)
    else:
        for key in (*THRESHOLDS, "skill"):
            parts[key] = 0.0
        report["error"] = "test_predictions.npy holds NaN or infinite values: no accuracy component"
    report["components"] = {k: round(val, 4) for k, val in parts.items()}
    reward = round(min(1.0, max(0.0, sum(parts.values()))), 4)
    assert math.isfinite(reward)
    return reward, report
