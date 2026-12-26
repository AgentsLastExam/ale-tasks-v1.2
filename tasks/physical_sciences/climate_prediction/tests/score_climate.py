"""Score a climate_prediction output directory: v1.1's verify_climate.py, recalibrated.

v1.1's structure and weights stay: the six required files, the array shapes and now the content
of the three preprocessing tensors are gates, then 0.05 for the CSV, 0.10 for each of four
error thresholds and 0.55 for skill. Every error is against member 0's own SSP245 fields
(CESM2 ssp245 r10i1p1f1, months 901-1020, coarsened to the data.zarr grid;
assets/truth/make_truth.py), in K and mm/day:

- monthly RMSE of tas and of pr over all 120 x 48 x 72 values;
- mean-map RMSE: the RMSE between the 120-month mean maps (48 x 72), the forced signal.

The thresholds allow for simulated internal variability. Two other members of the same
model (r11i1p1f1, r4i1p1f1) differ from member 0 by 1.98-2.01 K and 2.28 mm/day monthly and by
0.32-0.39 K and 0.21-0.26 mm/day on the mean map. Monthly: tas <= 2.3 K, pr <= 2.6 mm/day,
about 1.15 times the larger of the two members' errors. Mean map: tas <= 0.7 K, midway
between those members (0.354 K on average) and the no-forcing climatology (1.022 K); pr
<= 0.3 mm/day, 1.15 times r4i1p1f1's 0.257.

Skill (0.55) replaces v1.1's 1 - RMSE / RMSE(constant training mean), which a seasonal
climatology with no forcing passed at 0.65. It is the tas mean-map error placed between the
no-forcing baseline and a full-credit benchmark (not a lower bound),

    skill = clip((E_clim - E) / (E_clim - E_floor), 0, 1),

with E the prediction's tas mean-map RMSE, E_clim that of the calendar-month climatology of
member 0 over the three training scenarios (assets/train_climatology_member0.npy), and
E_floor the mean of r11i1p1f1's and r4i1p1f1's. pr has no skill term: the two members'
pr mean-map errors (0.21-0.26 mm/day) straddle the climatology's error (0.242 mm/day).
Passing the pr cutoffs alone does not demonstrate seasonal fidelity.

A prediction with any NaN or infinite value earns no accuracy component (v1.1's
min(1.0, nan) gave NaN the whole skill share). The CSV earns its 0.05 when it has the columns
ID and Prediction (others are ignored, as in v1.1), exactly 829,440 rows whose IDs follow
output_contract.json's template and order, and values equal to test_predictions.npy within
1e-5 relative or absolute (a float32 array written to six decimals from float64 values
passes).

Preprocessing is an archival gate, independent of the model. The metadata identifies
paired rows and storage modes and records training-channel moments even for raw exports.
Recompute moments and encodings from the training references, never by regressing on a
submission. Compare every month and cell at storage precision, including both broadcast
scalars. For aerosols also try the staged grids' linear interpolation and common boundary
conventions, with the same alignment on both splits.
"""

import csv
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
ARCHIVES = ("train_inputs", "train_outputs", "test_inputs")
MODES = ("raw", "zscore", "cell_zscore", "minmax", "cell_minmax")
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

def archive_spec(meta):
    if not isinstance(meta, dict):
        raise ValueError("expected a JSON object")
    scenarios = meta.get("train_ssps")
    if (not isinstance(scenarios, list) or len(scenarios) != len(TRAIN_SSPS)
            or not all(name in scenarios for name in TRAIN_SSPS)):
        raise ValueError("train_ssps must list the three training scenarios in saved order")
    layout = meta.get("train_layout", "scenario_major")
    if layout not in ("scenario_major", "month_major"):
        raise ValueError("unknown train_layout")
    blocks = np.arange(3 * MONTHS).reshape(3, MONTHS)[[TRAIN_SSPS.index(name) for name in scenarios]]
    rows = (blocks if layout == "scenario_major" else blocks.T).ravel()
    for key, expected in (("test_ssp", "ssp245"), ("target_member_id", 0), ("test_months", 120),
                          ("train_scenario_order", scenarios),
                          ("input_vars", list(INPUT_VARS)), ("output_vars", list(VARIABLES)),
                          ("input_channel_order", list(INPUT_VARS)), ("output_channel_order", list(VARIABLES))):
        if key in meta and meta[key] != expected:
            raise ValueError(f"{key} contradicts the output contract")
    shapes = meta.get("shapes", {})
    if not isinstance(shapes, dict):
        raise ValueError("shapes must be an object if supplied")
    for rel, shape in SHAPES.items():
        for key in (rel, Path(rel).stem):
            if key in shapes and shapes[key] != list(shape):
                raise ValueError(f"metadata shape for {key} contradicts the output contract")

    if "storage" in meta:
        storage = meta["storage"]
        if not isinstance(storage, dict) or any(storage.get(name) not in MODES for name in ARCHIVES):
            raise ValueError("storage must specify a supported mode for each preprocessing tensor")
        modes = {name: storage[name] for name in ARCHIVES}
    else:
        units = meta.get("array_units", {})
        modes = {name: "zscore" if isinstance(units, dict) and units.get(name) == "training-channel z-scores"
                 else "raw" for name in ARCHIVES}

    moments = {}
    norm = meta.get("normalization")
    if not isinstance(norm, dict):
        raise ValueError("missing training normalization statistics")
    for group, variables in (("input", INPUT_VARS), ("output", VARIABLES)):
        for stat in ("mean", "std"):
            key = f"{group}_{stat}"
            values = np.asarray(norm.get(key))
            if values.shape != (len(variables),) or values.dtype.kind not in "fiu" or not np.isfinite(values).all():
                raise ValueError(f"normalization.{key} must contain {len(variables)} finite numbers")
            for var, value in zip(variables, values):
                moments.setdefault(var, {})[stat] = float(value)
    return rows, f"{layout}: {', '.join(scenarios)}", modes, moments


def _expected(tensors, split, var):
    data = np.load(tensors / f"{split}_{var}.npy", allow_pickle=False)
    count = MONTHS * 3 if split == "train" else 120
    return data.reshape(count, -1).astype(np.float64)


def _linear_aerosols(data, grid):
    """Staged latitude centres (-89.0526 to 89.0526) and longitude centres (1.25 + 5j)."""
    source = np.linspace(-90 + 90 / 95, 90 - 90 / 95, 48)
    target = np.array(grid["y"])
    lower = np.searchsorted(source, target) - 1
    fraction = ((target - source[lower]) / (source[lower + 1] - source[lower]))[:, None]
    native = data.reshape(-1, 48, 72)
    lat = native[:, lower] * (1 - fraction) + native[:, lower + 1] * fraction
    shift = (np.array(grid["x"]) - (1.25 + 5 * np.arange(72))) / 5
    linear = lat * (1 - shift) + np.roll(lat, -1, axis=2) * shift
    yield linear.reshape(data.shape)
    for edge in (lat[:, :, -1] + shift[-1] * (lat[:, :, -1] - lat[:, :, -2]),
                 lat[:, :, -1], native[:, :, -1], 0):
        linear[:, :, -1] = edge
        yield linear.reshape(data.shape)


def _alignments(train, test, var, tensors):
    yield "native", train, test
    if var in ("SO2", "BC"):
        grid = json.loads((tensors.parent / "grid.json").read_text())
        edges = ("periodic", "extrapolated", "clamped", "native_edge", "zero_edge")
        yield from zip(edges, _linear_aerosols(train, grid), _linear_aerosols(test, grid))


def _encoding(train, mode, moments):
    if mode == "raw":
        return 0., 1.
    if mode == "zscore":
        return moments["mean"], moments["std"]
    if mode == "cell_zscore":
        offset, scale = train.mean(axis=0), train.std(axis=0)
    else:
        axis = 0 if mode == "cell_minmax" else None
        offset = train.min(axis=axis)
        scale = train.max(axis=axis) - offset
    return offset, np.where(scale > 0, scale, 1.)


def _compare(saved, raw, rows, offset, scale, channel_std):
    """Maximum pointwise discrepancy in multiples of the rounding allowance."""
    half_precision = saved.dtype.kind == "f" and saved.dtype.itemsize == 2
    worst = 0.
    for start in range(0, len(saved), 128):
        block = slice(start, start + 128)
        actual = np.asarray(saved[block], dtype=np.float64).reshape(len(saved[block]), -1)
        if not np.isfinite(actual).all():
            return math.inf
        expected = raw[rows[block]]
        centered = expected - offset
        tolerance = 2e-6 * (channel_std + np.abs(expected) + np.abs(offset))
        if half_precision:
            tolerance += 5e-4 * np.abs(centered) + np.minimum(3e-8 * scale, 1e-6 * channel_std)
        with np.errstate(over="ignore"):
            worst = max(worst, float(np.max(np.abs(actual * scale - centered) / tolerance)))
    return worst


def check_tensors(arrays: dict, tensors: Path, spec) -> tuple[bool, dict]:
    rows, layout, modes, moments = spec
    report = {"row_order": layout, "storage": modes, "alignment": {}, "failures": [],
              "max_error_in_tolerance_units": {name: {} for name in ARCHIVES}}
    for var in (*INPUT_VARS, *VARIABLES):
        is_input = var in INPUT_VARS
        index = (INPUT_VARS if is_input else VARIABLES).index(var)
        name = "train_inputs" if is_input else "train_outputs"
        train = _expected(tensors, "train", var)
        test = _expected(tensors, "test", var) if is_input else None
        best = None
        for alignment, aligned, window in _alignments(train, test, var, tensors):
            std = aligned.std()
            limit = (1e-5 if var == "tas" else 2e-6) * std
            if abs(moments[var]["mean"] - aligned.mean()) > limit or abs(moments[var]["std"] - std) > limit:
                continue
            splits = [(name, aligned, rows)]
            if is_input:
                splits.append(("test_inputs", window, np.arange(len(window))))
            errors = {}
            for split, raw, order in splits:
                saved = arrays[f"processed/{split}.npy"][:, index]
                offset, scale = _encoding(aligned, modes[split], moments[var])
                errors[split] = _compare(saved, raw, order, offset, scale, std)
            if best is None or max(errors.values()) < max(best.values()):
                best = errors
                report["alignment"][var] = alignment
            if max(errors.values()) <= 1:
                break
        if best is None:
            report["failures"].append(f"metadata normalization for {var} does not match training data")
            continue
        for split, error in best.items():
            report["max_error_in_tolerance_units"][split][var] = round(error, 6) if math.isfinite(error) else "inf"
            if error > 1:
                report["failures"].append(f"{split} {var}: inconsistent values, row order or normalization")
    return not report["failures"], report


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
    truth = np.load(assets / "ssp245_test_r10i1p1f1.npy", allow_pickle=False).astype(np.float64)
    others = [np.load(assets / f"ssp245_test_{member}.npy", allow_pickle=False).astype(np.float64)
              for member in ("r11i1p1f1", "r4i1p1f1")]
    clim = np.load(assets / "train_climatology_member0.npy", allow_pickle=False).astype(np.float64)
    baseline = clim[[m - 1 for m in TEST_CALENDAR_MONTHS]]
    grid = json.loads((assets / "grid.json").read_text())
    return {
        "truth": truth,
        "y": grid["y"],
        "x": grid["x"],
        "e_clim": _mean_map_rmse(baseline[:, 0], truth[:, 0]),
        "e_floor": float(np.mean([_mean_map_rmse(o[:, 0], truth[:, 0]) for o in others])),
    }


def forecast_diagnostics(preds, truth, skill):
    """Unscored resolution beyond proficiency and seasonal rain after removing the mean map."""
    rain = preds[:, 1]
    error = (rain - truth[:, 1]).reshape(10, 12, *rain.shape[1:]).mean(axis=0)
    seasonal = _rmse(error, error.mean(axis=0))
    return {"unclipped_tas_skill": skill if math.isfinite(skill) else str(skill),
            "pr_seasonal_cycle_rmse_mm_day": seasonal if math.isfinite(seasonal) else str(seasonal),
            "pr_min_mm_day": float(rain.min()),
            "pr_below_minus_1e-5_mm_day": int(np.count_nonzero(rain < -1e-5))}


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
    try:
        meta = json.loads((output_dir / "processed/metadata.json").read_text(encoding="utf-8-sig"))
        spec = archive_spec(meta)
    except (OSError, ValueError, TypeError, OverflowError, RecursionError) as exc:
        return 0.0, {"error": f"processed/metadata.json: {exc}"}
    tensors_ok, tensors_report = check_tensors(arrays, assets / "tensors", spec)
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
        report["diagnostics"] = forecast_diagnostics(preds, truth, skill)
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
