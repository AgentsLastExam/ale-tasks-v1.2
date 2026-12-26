"""Reference pipeline for physical_sciences/climate_prediction, run live from the Task's inputs.

It does what the instruction lists: open data.zarr with cftime decoding; build the training
tensors from ssp126, ssp370 and ssp585 (all 1021 months each, member 0 targets) and the test
inputs from ssp245's last 120 months, with CO2 and CH4 broadcast to the grid and the aerosol
maps' latitude/longitude renamed to y/x; fit the normalization on the training split; predict;
write the six files of output_contract.json.

The reference prediction is scenario interpolation: for each test month, ssp245's CO2 places it
between ssp126 and ssp370 at the same month, and the prediction is the same linear mix of the
two scenarios' fields, averaged over the three members (fitting on all members is allowed;
the saved targets are member 0's). The other methods are the calibration cases' predictors;
generated cases use case-local copies, with the options their solve.sh passes.

usage: solve.py [--method NAME] [--predictions FILE] [--tensors KIND] [--metadata full|empty]
                [--csv STYLE] [--nan-cell] [--standardized-predictions] [--transpose-grid]
methods: interp (the reference), co2 and co2_ch4 (pattern scaling on member 0), co2_member_mean
(fitted on the 3-member mean), scenario_average (ssp126 and ssp370 member 0, 50/50, no model),
climatology (training calendar months), constant (training mean), copy_ssp370, zeros, all_nan;
--predictions takes the prediction from a .npy file instead.
tensors: raw; standardized (per channel) and cell_standardized (per grid cell), both with
training statistics; aerosol_interpolated (SO2 and BC interpolated linearly onto y/x, longitude
periodic, instead of renamed); blocks_reordered (ssp585, ssp126, ssp370); months_outer (rows by
month, then scenario); channel_last; and wrong ones: zeros, placeholder (uint8 zeros), random,
member1_outputs, test_first_120 (ssp245 months 0-119), test_ssp370 (ssp370 months 901-1020),
test_window_stats (test inputs z-scored with their own statistics).
csv: contract, float64_values, pandas_index, latitude_longitude_ids (the aerosol grid),
lat_lon_2d (IDs from data.zarr's 2-D lat and lon), x_before_y, crlf, scientific,
quoted_swapped (quoted, Prediction before ID), four_decimals, none.
"""

import argparse
import json
from pathlib import Path

import numpy as np
import xarray as xr

BASE = Path("/media/user/data/agenthle/physical_sciences/climate_prediction/base")
INPUT_VARS = ("CO2", "SO2", "CH4", "BC", "rsdt")
OUTPUT_VARS = ("tas", "pr")
TRAIN_SSPS = ("ssp126", "ssp370", "ssp585")
TEST = slice(901, 1021)


def load():
    return xr.open_zarr(BASE / "input/data.zarr", decode_times=xr.coders.CFDatetimeCoder(use_cftime=True))


def inputs(ds, ssp, sl=slice(None), interpolate=False):
    """(months, 5, 48, 72): CO2, SO2, CH4, BC, rsdt; scalars broadcast, aerosol maps on y/x."""
    d = ds.sel(ssp=ssp).isel(time=sl)
    grid = xr.zeros_like(d["rsdt"])  # (time, y, x)
    chans = []
    for var in INPUT_VARS:
        da = d[var]
        if "latitude" in da.dims and interpolate:
            wrap = da.isel(longitude=0).assign_coords(longitude=da.longitude[0] + 360)
            da = xr.concat([da, wrap], "longitude").interp(
                latitude=d.y.values, longitude=d.x.values, method="linear", kwargs={"fill_value": None})
            da = da.rename({"latitude": "y", "longitude": "x"}).assign_coords(y=d.y, x=d.x)
        elif "latitude" in da.dims:
            da = da.rename({"latitude": "y", "longitude": "x"}).assign_coords(y=d.y, x=d.x)
        if da.dims == ("time",):
            da = da + grid
        chans.append(da.transpose("time", "y", "x").values.astype(np.float32))
    return np.stack(chans, axis=1)


def outputs(ds, ssp, member=0, sl=slice(None)):
    d = ds.sel(ssp=ssp, member_id=member).isel(time=sl)
    return np.stack([d[v].transpose("time", "y", "x").values for v in OUTPUT_VARS], axis=1).astype(np.float32)


def fields(ds, ssp):
    """(time, member, var, y, x) targets of one scenario, float64."""
    d = ds.sel(ssp=ssp)
    return np.stack([d[v].transpose("time", "member_id", "y", "x").values for v in OUTPUT_VARS], axis=2).astype(np.float64)


def pattern_scaling(ds, forcings, member_mean=False):
    """Per cell and calendar month, least squares y = a + b . forcings over the three training scenarios."""
    months = np.array([t.month for t in ds.time.values])
    preds = np.zeros((120, 2, 48, 72))
    scen = {s: fields(ds, s) for s in TRAIN_SSPS}
    for cm in range(1, 13):
        idx = np.where(months == cm)[0]
        X = np.concatenate([np.stack([ds[f].sel(ssp=s).values[idx] for f in forcings], axis=1) for s in TRAIN_SSPS])
        Y = np.concatenate([(scen[s][idx].mean(axis=1) if member_mean else scen[s][idx, 0]).reshape(len(idx), -1)
                            for s in TRAIN_SSPS])
        mu, sd = X.mean(0), X.std(0)
        A = np.concatenate([np.ones((len(X), 1)), (X - mu) / sd], axis=1)
        coef = np.linalg.lstsq(A, Y, rcond=None)[0]
        tidx = 901 + np.where(months[TEST] == cm)[0]
        Xt = np.stack([ds[f].sel(ssp="ssp245").values[tidx] for f in forcings], axis=1)
        At = np.concatenate([np.ones((len(tidx), 1)), (Xt - mu) / sd], axis=1)
        preds[tidx - 901] = (At @ coef).reshape(len(tidx), 2, 48, 72)
    return preds


def predict(ds, method, train_out):
    months = np.array([t.month for t in ds.time.values])
    if method == "interp":
        co2 = {s: ds["CO2"].sel(ssp=s).values[TEST] for s in ("ssp126", "ssp245", "ssp370")}
        w = (co2["ssp245"] - co2["ssp126"]) / (co2["ssp370"] - co2["ssp126"])
        lo, hi = fields(ds, "ssp126")[TEST].mean(axis=1), fields(ds, "ssp370")[TEST].mean(axis=1)
        return lo + w[:, None, None, None] * (hi - lo)
    if method == "co2":
        return pattern_scaling(ds, ["CO2"])
    if method == "co2_ch4":
        return pattern_scaling(ds, ["CO2", "CH4"])
    if method == "co2_member_mean":
        return pattern_scaling(ds, ["CO2"], member_mean=True)
    if method == "climatology":
        train_months = np.tile(months, len(TRAIN_SSPS))
        clim = np.stack([train_out[train_months == cm].astype(np.float64).mean(0) for cm in range(1, 13)])
        return clim[months[TEST] - 1]
    if method == "constant":
        return np.repeat(train_out.astype(np.float64).mean(0, keepdims=True), 120, axis=0)
    if method == "scenario_average":
        return (fields(ds, "ssp126")[TEST, 0] + fields(ds, "ssp370")[TEST, 0]) / 2
    if method == "copy_ssp370":
        return outputs(ds, "ssp370", sl=TEST).astype(np.float64)
    if method == "zeros":
        return np.zeros((120, 2, 48, 72))
    if method == "all_nan":
        return np.full((120, 2, 48, 72), np.nan)
    raise SystemExit(f"unknown method {method}")


def write_csv(path, preds, lat, lon, style):
    """lat[iy, ix] and lon[iy, ix]: the coordinates the IDs are formatted from."""
    order = ("t", "v", "x", "y") if style == "x_before_y" else ("t", "v", "y", "x")
    value_format = {"scientific": "{:.8e}", "four_decimals": "{:.4f}"}.get(style, "{:.6f}")
    header = {"pandas_index": ",ID,Prediction", "quoted_swapped": '"Prediction","ID"'}.get(style, "ID,Prediction")
    ny, nx = lat.shape
    lines = [header]
    k = 0
    for t in range(120):
        for v, var in enumerate(OUTPUT_VARS):
            for a in range(ny if order[2] == "y" else nx):
                for b in range(nx if order[2] == "y" else ny):
                    iy, ix = (a, b) if order[2] == "y" else (b, a)
                    rid = f"t{t:03d}_{var}_{lat[iy, ix]:.2f}_{lon[iy, ix]:.2f}"
                    value = value_format.format(preds[t, v, iy, ix])
                    if style == "quoted_swapped":
                        lines.append(f'"{value}","{rid}"')
                    elif style == "pandas_index":
                        lines.append(f"{k},{rid},{value}")
                    else:
                        lines.append(f"{rid},{value}")
                    k += 1
    end = "\r\n" if style == "crlf" else "\n"
    with open(path, "w", newline="") as f:
        f.write(end.join(lines) + end)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--method", default="interp")
    ap.add_argument("--predictions")
    ap.add_argument("--tensors", default="raw", choices=(
        "raw", "standardized", "cell_standardized", "aerosol_interpolated", "blocks_reordered", "months_outer",
        "channel_last", "zeros", "placeholder", "random", "member1_outputs", "test_first_120", "test_ssp370",
        "test_window_stats"))
    ap.add_argument("--metadata", default="full", choices=("full", "empty"))
    ap.add_argument("--csv", default="contract", choices=(
        "contract", "float64_values", "pandas_index", "latitude_longitude_ids", "lat_lon_2d", "x_before_y", "crlf",
        "scientific", "quoted_swapped", "four_decimals", "none"))
    ap.add_argument("--nan-cell", action="store_true")
    ap.add_argument("--standardized-predictions", action="store_true")
    ap.add_argument("--transpose-grid", action="store_true")
    args = ap.parse_args()

    ds = load()
    train_in = np.concatenate([inputs(ds, s) for s in TRAIN_SSPS])
    train_out = np.concatenate([outputs(ds, s) for s in TRAIN_SSPS])
    test_in = inputs(ds, "ssp245", TEST)
    in_mean, in_std = train_in.mean(axis=(0, 2, 3), dtype=np.float64), train_in.std(axis=(0, 2, 3), dtype=np.float64)
    out_mean, out_std = train_out.mean(axis=(0, 2, 3), dtype=np.float64), train_out.std(axis=(0, 2, 3), dtype=np.float64)

    if args.predictions:
        preds = np.load(args.predictions).astype(np.float64)
    else:
        preds = predict(ds, args.method, train_out)
    if args.nan_cell:
        preds[0, 0, 0, 0] = np.nan
    if args.standardized_predictions:
        preds = (preds - out_mean[None, :, None, None]) / out_std[None, :, None, None]

    def std(a, mean, sd):
        return ((a - mean[None, :, None, None]) / sd[None, :, None, None]).astype(np.float32)

    def cell_std(a, ref):
        mean, sd = ref.mean(axis=0, dtype=np.float64), ref.std(axis=0, dtype=np.float64)
        return ((a - mean) / np.where(sd > 0, sd, 1.0)).astype(np.float32)

    def by_scenario(fn, ssps):
        return np.concatenate([fn(ds, s) for s in ssps])

    tensors = (train_in, train_out, test_in)
    kind = args.tensors
    if kind == "standardized":
        tensors = (std(train_in, in_mean, in_std), std(train_out, out_mean, out_std), std(test_in, in_mean, in_std))
    elif kind == "cell_standardized":
        tensors = (cell_std(train_in, train_in), cell_std(train_out, train_out), cell_std(test_in, train_in))
    elif kind == "aerosol_interpolated":
        tensors = (np.concatenate([inputs(ds, s, interpolate=True) for s in TRAIN_SSPS]), train_out,
                   inputs(ds, "ssp245", TEST, interpolate=True))
        in_mean = tensors[0].mean(axis=(0, 2, 3), dtype=np.float64)
        in_std = tensors[0].std(axis=(0, 2, 3), dtype=np.float64)
    elif kind == "blocks_reordered":
        order = ("ssp585", "ssp126", "ssp370")
        tensors = (by_scenario(inputs, order), by_scenario(outputs, order), test_in)
    elif kind == "months_outer":
        tensors = tuple(np.stack(np.split(a, len(TRAIN_SSPS)), axis=1).reshape(a.shape) for a in (train_in, train_out)) + (test_in,)
    elif kind == "channel_last":
        tensors = tuple(a.transpose(0, 2, 3, 1) for a in tensors)
    elif kind in ("zeros", "placeholder"):
        dtype = np.uint8 if kind == "placeholder" else np.float32
        tensors = tuple(np.zeros(a.shape, dtype) for a in tensors)
    elif kind == "random":
        rng = np.random.default_rng(0)
        tensors = tuple(rng.standard_normal(a.shape, dtype=np.float32) for a in tensors)
    elif kind == "member1_outputs":
        tensors = (train_in, by_scenario(lambda d, s: outputs(d, s, member=1), TRAIN_SSPS), test_in)
    elif kind == "test_first_120":
        tensors = (train_in, train_out, inputs(ds, "ssp245", slice(0, 120)))
    elif kind == "test_ssp370":
        tensors = (train_in, train_out, inputs(ds, "ssp370", TEST))
    elif kind == "test_window_stats":
        t_mean, t_std = test_in.mean(axis=(0, 2, 3), dtype=np.float64), test_in.std(axis=(0, 2, 3), dtype=np.float64)
        tensors = (std(train_in, in_mean, in_std), std(train_out, out_mean, out_std), std(test_in, t_mean, t_std))

    out = BASE / "output"
    (out / "processed").mkdir(parents=True, exist_ok=True)
    (out / "submissions").mkdir(parents=True, exist_ok=True)
    for name, arr in zip(("train_inputs", "train_outputs", "test_inputs"), tensors):
        np.save(out / f"processed/{name}.npy", arr)
    saved = preds.astype(np.float32)
    np.save(out / "processed/test_predictions.npy", saved.transpose(0, 1, 3, 2) if args.transpose_grid else saved)
    mode = {"standardized": "zscore", "test_window_stats": "zscore", "cell_standardized": "cell_zscore"}.get(kind, "raw")
    meta = {
        "input_vars": list(INPUT_VARS), "output_vars": list(OUTPUT_VARS),
        "train_ssps": list(order if kind == "blocks_reordered" else TRAIN_SSPS),
        "train_layout": "month_major" if kind == "months_outer" else "scenario_major",
        "storage": dict.fromkeys(("train_inputs", "train_outputs", "test_inputs"), mode),
        "test_ssp": "ssp245", "target_member_id": 0, "test_months": 120,
        "method": Path(args.predictions).name if args.predictions else args.method,
        "tensors": args.tensors, "units": {"tas": "K", "pr": "mm/day"},
        "shapes": {"train_inputs": list(train_in.shape), "train_outputs": list(train_out.shape),
                   "test_inputs": list(test_in.shape), "test_predictions": [120, 2, 48, 72]},
        "normalization": {"input_mean": in_mean.tolist(), "input_std": in_std.tolist(),
                          "output_mean": out_mean.tolist(), "output_std": out_std.tolist()},
    }
    (out / "processed/metadata.json").write_text("{}" if args.metadata == "empty" else json.dumps(meta, indent=1))
    if args.csv != "none":
        y, x = ds.y.values, ds.x.values
        if args.csv == "latitude_longitude_ids":
            y, x = ds.latitude.values, ds.longitude.values
        lat, lon = np.meshgrid(y, x, indexing="ij")
        if args.csv == "lat_lon_2d":  # data.zarr's 2-D lat and lon have dims (x, y)
            lat, lon = ds.lat.values.T, ds.lon.values.T
        write_csv(out / "submissions/kaggle_submission.csv", preds if args.csv == "float64_values" else saved, lat, lon,
                  args.csv)
    print(f"method {args.method}: wrote {out}; tas mean {np.nanmean(saved[:, 0]):.3f}")


if __name__ == "__main__":
    main()
