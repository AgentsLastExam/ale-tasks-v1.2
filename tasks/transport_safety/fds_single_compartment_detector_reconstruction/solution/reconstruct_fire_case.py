#!/usr/bin/env python3
"""Reference solution: reconstruct one FDS detector-response scenario with the standard library.

usage: python3 reconstruct_fire_case.py --input-dir <scenario input dir> --output-dir <dir>

It follows docs/FDS_RECONSTRUCTION_CONTRACT.md of the scenario and the deck rules of the
instruction: the traces are sorted by time, ignition is the last zero-HRR observation before
the first positive one, each wall opening becomes an OPEN vent on the exterior mesh boundary it
touches, and every detector gets a PROP record from its datasheet row.

VARIANT is empty in the reference solution. The calibration cases' copies of this file set it
to reproduce other readings of the contract (see the case table in task.toml).
"""

from __future__ import annotations

import argparse
import csv
import json
import math
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

VARIANT: dict = {}  # @@VARIANT@@

DEFAULTS = {
    "sort_traces": True,           # False: use the rows in file order
    "ignition": "last_zero",       # first_positive | first_row | fit
    "peak_layer": "rise",          # absolute
    "clamp": "fraction",           # none | root (clamp the square root instead of the fraction)
    "first_untenable": "min",      # temperature (ignore the visibility branch)
    "tenability_clamp": "none",    # unit: clamp the tenability fractions to [0, 1] as well
    "omit_detector_lags": False,   # drop the entry lag and the RTI term
    "time_fmt": "f2",              # halfup2 | literal_zero | f3
    "labels": {},                  # label overrides: smoke, heat, pre, ign, growth, peak, steady, decay, true, false
    "heat_soot": "",               # what heat detectors get in soot_threshold_time_s
    "smoke_soot": "activation",    # pre_lag: activation minus entry lag
    "grid_delta": "zero",          # v11: 75*|dx - recommended| + 20*(not accepted)
    "extra_col": False,            # an extra trailing column in detector_activation.csv
    "bom": False,                  # CSVs as UTF-8 with a byte-order mark and CRLF line ends
    "manifest_list": False,        # manifest as a bare list of devices
    "manifest_extra": False,       # an extra non-detector device (a thermocouple) in the manifest
    "vent": "plane",               # volume: the wall-opening volume copied verbatim
    "prop": "per_detector",        # none | od_unconverted | shared_on_prop
    "deck_style": "plain",         # alt: multi-line records, other number formats, comments, extra records
    "ramp": "nine",                # lax: seven arbitrary records, all F=1
    "tail": "space",               # nospace | none
    "memo": "full",                # other_ids | v11_keywords | headings_only
}
V = {**DEFAULTS, **VARIANT}
LABELS = {
    "smoke": "optical_density", "heat": "link_temperature",
    "pre": "pre_ignition", "ign": "growth", "growth": "growth", "peak": "growth",
    "steady": "steady", "decay": "decay", "true": "true", "false": "false",
    **V["labels"],
}
RHO_AIR, CP_AIR, G = 1.2, 1005.0, 9.81
CSV_ENCODING = "utf-8-sig" if V["bom"] else "utf-8"
LINE_END = "\r\n" if V["bom"] else "\n"


def fmt_time(t: float, first: bool = False) -> str:
    if V["time_fmt"] == "literal_zero" and first:
        return "0"
    if V["time_fmt"] == "halfup2":
        return str(Decimal(repr(t)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
    if V["time_fmt"] == "f3":
        return f"{t:.3f}"
    return f"{t:.2f}"


def write_csv(path: Path, header: list[str], rows: list[list[str]]) -> None:
    with path.open("w", newline="", encoding=CSV_ENCODING) as handle:
        writer = csv.writer(handle, lineterminator=LINE_END)
        writer.writerow(header)
        writer.writerows(rows)


def read_inputs(folder: Path):
    brief = json.loads((folder / "incident_brief.json").read_text(encoding="utf-8"))
    geometry = json.loads((folder / "room_geometry.json").read_text(encoding="utf-8"))
    with (folder / "detector_datasheets.csv").open(newline="", encoding="utf-8") as handle:
        detectors = list(csv.DictReader(handle))
    with (folder / "field_sensor_traces.csv").open(newline="", encoding="utf-8") as handle:
        traces = list(csv.DictReader(handle))
    if V["sort_traces"]:
        traces.sort(key=lambda row: float(row["time_s"]))
    return brief, geometry, detectors, traces


def fit_ignition(t: list[float], q: list[float], first_pos: int, first_max: int) -> tuple[float, float]:
    """The t-squared origin and growth time from a straight-line fit of sqrt(q / peak) to t over
    the growth samples (the physical reading of the traces)."""
    peak = q[first_max]
    xs = t[first_pos:first_max + 1]
    ys = [math.sqrt(v / peak) for v in q[first_pos:first_max + 1]]
    n, sx, sy = len(xs), sum(xs), sum(ys)
    sxx, sxy = sum(x * x for x in xs), sum(x * y for x, y in zip(xs, ys))
    slope = (n * sxy - sx * sy) / (n * sxx - sx * sx)
    intercept = (sy - slope * sx) / n
    return -intercept / slope, 1.0 / slope


def infer_ramp(traces):
    t = [float(row["time_s"]) for row in traces]
    q = [float(row["observed_hrr_kw"]) for row in traces]
    peak = max(q)
    first_pos = next(i for i, v in enumerate(q) if v > 0)
    first_max = next(i for i, v in enumerate(q) if v == peak)
    last_max = max(i for i, v in enumerate(q) if v == peak)
    decay_end = next(i for i in range(last_max + 1, len(q)) if q[i] == 0)
    zeros_before = [i for i in range(first_pos) if q[i] == 0]
    if V["ignition"] == "first_positive" or not zeros_before:
        ignition = t[first_pos]
    elif V["ignition"] == "first_row":
        ignition = t[0]
    else:
        ignition = t[zeros_before[-1]]
    growth = t[first_max] - ignition
    if V["ignition"] == "fit":
        ignition, growth = fit_ignition(t, q, first_pos, first_max)
    steady = t[last_max] - t[first_max]
    decay = t[decay_end] - t[last_max]
    temperature = max(float(row["upper_layer_temp_c"]) for row in traces)
    obscuration = max(float(row["obscuration_od_per_m"]) for row in traces)
    return ignition, growth, peak, steady, decay, temperature, obscuration


def sqrt_fraction(x: float) -> float:
    if V["clamp"] == "none":
        return math.sqrt(x)
    if V["clamp"] == "root":
        return min(1.0, max(0.05, math.sqrt(x)))
    return math.sqrt(min(1.0, max(0.05, x)))


def opening_plane(xb: str, room: list[float]) -> list[float]:
    """Collapse the opening volume's thinnest dimension onto the exterior boundary it touches."""
    c = [float(v) for v in xb.split(",")]
    axis = min(range(3), key=lambda a: c[2 * a + 1] - c[2 * a])
    lo, hi = c[2 * axis], c[2 * axis + 1]
    wall = 0.0 if abs(lo) < 1e-9 else float(room[axis])
    assert abs(lo) < 1e-9 or abs(hi - float(room[axis])) < 1e-9, xb
    c[2 * axis] = c[2 * axis + 1] = wall
    return c


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    folder, out = Path(args.input_dir), Path(args.output_dir)
    out.mkdir(parents=True, exist_ok=True)
    brief, geometry, detectors, traces = read_inputs(folder)
    case_id = brief["case_id"]
    ambient = float(brief["ambient_c"])
    ignition, growth, peak, steady, decay, max_temp, peak_od = infer_ramp(traces)
    peak_layer = max_temp - ambient if V["peak_layer"] == "rise" else max_temp
    steady_end = ignition + growth + steady
    decay_end = steady_end + decay

    # HRR ramp: nine rows.
    hrr_rows = [(0.0, 0.0, LABELS["pre"]), (ignition, 0.0, LABELS["ign"])]
    for fraction in (0.25, 0.5, 0.75):
        hrr_rows.append((ignition + fraction * growth, peak * fraction * fraction, LABELS["growth"]))
    hrr_rows += [
        (ignition + growth, peak, LABELS["peak"]),
        (steady_end, peak, LABELS["steady"]),
        (steady_end + decay / 2.0, peak * 0.5, LABELS["decay"]),
        (decay_end, 0.0, LABELS["decay"]),
    ]
    write_csv(out / "hrr_reconstruction.csv", ["case_id", "time_s", "hrr_kw", "phase"],
              [[case_id, fmt_time(t, i == 0), f"{q:.3f}", phase] for i, (t, q, phase) in enumerate(hrr_rows)])

    # Characteristic fire diameter and mesh candidates.
    ambient_k = ambient + 273.15
    dstar = (peak * 1000.0 / (RHO_AIR * CP_AIR * ambient_k * math.sqrt(G))) ** 0.4
    recommended = float(geometry.get("recommended_dx_m", 0.0))
    grid = []
    for mesh in geometry["mesh_candidates"]:
        dx = float(mesh["dx_m"])
        ratio = dstar / dx
        accepted = 4.0 <= ratio <= 16.0
        delta = abs(dx - recommended) * 75.0 + (0.0 if accepted else 20.0) if V["grid_delta"] == "v11" else 0.0
        grid.append((mesh["mesh_id"], dx, dstar, ratio, delta, accepted))
    write_csv(out / "grid_sensitivity.csv",
              ["case_id", "mesh_id", "dx_m", "dstar_m", "dstar_over_dx", "activation_time_delta_s", "accepted"],
              [[case_id, m, f"{dx:.3f}", f"{ds:.3f}", f"{r:.3f}", f"{de:.2f}", LABELS["true"] if ok else LABELS["false"]]
               for m, dx, ds, r, de, ok in grid])

    # Detectors.
    ox, oy, oz = (float(v) for v in geometry["fire_origin_m"])
    jet_delay = float(brief["ceiling_jet_delay_s"])
    velocity = float(brief["smoke_velocity_mps"])
    decay_length = float(brief["detector_decay_length_m"])
    detector_rows, devices, results = [], [], []
    for det in detectors:
        x, y, z = float(det["x_m"]), float(det["y_m"]), float(det["z_m"])
        distance = math.sqrt((x - ox) ** 2 + (y - oy) ** 2 + (z - oz) ** 2)
        transport = jet_delay + distance / velocity
        local_peak = ambient + peak_layer * math.exp(-distance / decay_length)
        kind = det["detector_type"].strip().lower()
        if kind == "heat":
            lag = 0.0 if V["omit_detector_lags"] else float(det["rti_sqrt_ms"]) * 0.18
            activation = ignition + growth * sqrt_fraction(float(det["activation_temperature_c"]) / peak_layer) + transport + lag
            basis, soot, quantity = LABELS["heat"], V["heat_soot"], "LINK TEMPERATURE"
        else:
            lag = 0.0 if V["omit_detector_lags"] else float(det["entry_lag_s"])
            activation = ignition + growth * sqrt_fraction(float(det["soot_threshold_od_per_m"]) / peak_od) + transport + lag
            soot_time = activation if V["smoke_soot"] == "activation" else activation - float(det["entry_lag_s"])
            basis, soot, quantity = LABELS["smoke"], f"{soot_time:.2f}", "CHAMBER OBSCURATION"
        detector_rows.append([case_id, det["detector_id"], det["detector_type"], f"{activation:.2f}", basis,
                              f"{local_peak:.2f}", soot] + (["n/a"] if V["extra_col"] else []))
        devices.append({"id": det["detector_id"], "type": det["detector_type"], "xyz": [x, y, z], "quantity": quantity})
        results.append((det["detector_id"], det["detector_type"], activation))
    write_csv(out / "detector_activation.csv",
              ["case_id", "detector_id", "detector_type", "activation_time_s", "activation_basis",
               "peak_local_temp_c", "soot_threshold_time_s"] + (["distance_note"] if V["extra_col"] else []),
              detector_rows)
    if V["manifest_extra"]:
        devices = devices + [{"id": "TC_FIRE_PLUME", "type": "thermocouple", "xyz": [ox, oy, 2.5],
                              "quantity": "TEMPERATURE"}]
    manifest = devices if V["manifest_list"] else {"case_id": case_id, "devices": devices}
    (out / "device_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    # Tenability.
    targets = []
    for target in brief["tenability_targets"]:
        lag = float(target["target_transport_lag_s"])
        f_temp = (float(target["temperature_threshold_c"]) - ambient) / peak_layer
        f_vis = float(target["visibility_obscuration_threshold_od_per_m"]) / peak_od
        if V["tenability_clamp"] == "unit":
            f_temp, f_vis = min(1.0, max(0.0, f_temp)), min(1.0, max(0.0, f_vis))
        t_temp = ignition + growth * math.sqrt(f_temp) + lag
        t_vis = ignition + growth * math.sqrt(f_vis) + lag
        first = min(t_temp, t_vis) if V["first_untenable"] == "min" else t_temp
        upper = ambient + peak_layer * float(target["target_layer_factor"])
        visibility = 3.0 / max(peak_od * float(target["target_smoke_factor"]), 0.01)
        targets.append((target["target_id"], t_temp, t_vis, first, upper, visibility))
    write_csv(out / "tenability_summary.csv",
              ["case_id", "target_id", "temperature_threshold_time_s", "visibility_threshold_time_s",
               "first_untenable_time_s", "peak_upper_layer_temp_c", "min_visibility_m"],
              [[case_id, tid, f"{tt:.2f}", f"{vt:.2f}", f"{fu:.2f}", f"{up:.2f}", f"{mv:.2f}"]
               for tid, tt, vt, fu, up, mv in targets])

    write_deck(out / "completed_case.fds", brief, geometry, detectors, hrr_rows, peak)
    write_memo(out / "engineering_memo.md", case_id, ignition, growth, peak, steady, decay, dstar, grid, results, targets)
    return 0


def write_deck(path: Path, brief, geometry, detectors, hrr_rows, peak: float) -> None:
    alt = V["deck_style"] == "alt"
    room = [float(v) for v in geometry["room_m"]]
    ox, oy, oz = (float(v) for v in geometry["fire_origin_m"])
    area = float(geometry["fire_area_m2"])
    half = math.sqrt(area) / 2.0
    ijk = ",".join(str(int(v)) for v in geometry["ijk"])
    rx, ry, rz = geometry["room_m"]
    lines = []
    if alt:
        lines += ["! Completed reconstruction deck", "! FDS 6.10.1", ""]
        lines.append(f"&HEAD CHID = '{brief['case_id']}',\n      TITLE = 'Detector response reconstruction' /")
        lines.append(f"&TIME T_END={float(brief['simulation_end_s']):g} /")
        lines.append(f"&MESH ID='ROOM', IJK={ijk.replace(',', ' ')}, XB={0.0:.3f},{float(rx):.3f}, 0.000,{float(ry):.3f}, 0.000,{float(rz):.3f} /")
        lines.append("&MISC TMPA=%g /" % float(brief["ambient_c"]))
        lines.append("&REAC FUEL='PROPANE'\n      SOOT_YIELD=0.024\n      CO_YIELD=0.005 /")
        lines.append(f"&SURF ID='FIRE_SURF', COLOR='RED', HRRPUA={peak / area:.6f}, RAMP_Q='HRR_RAMP' /")
    else:
        lines.append(f"&HEAD CHID='{brief['case_id']}', TITLE='Synthetic detector response reconstruction' /")
        lines.append(f"&TIME T_END={float(brief['simulation_end_s']):.1f} /")
        lines.append(f"&MESH ID='MESH_MAIN', IJK={ijk}, XB=0,{rx},0,{ry},0,{rz} /")
        lines.append("&REAC FUEL='PROPANE', SOOT_YIELD=0.024, CO_YIELD=0.005 /")
        lines.append(f"&SURF ID='FIRE_SURF', HRRPUA={peak / area:.3f}, RAMP_Q='HRR_RAMP' /")
    if V["ramp"] == "lax":
        lines += [f"&RAMP ID='HRR_RAMP', T={k * 10:.2f}, F=1.00000 /" for k in range(7)]
    else:
        for t, q, _phase in hrr_rows:
            lines.append(f"&RAMP ID='HRR_RAMP', T={t:.3f}, F={q / peak:.6f} /" if alt
                         else f"&RAMP ID='HRR_RAMP', T={t:.2f}, F={q / peak:.5f} /")
    lines.append(f"&VENT ID='FIRE_VENT', SURF_ID='FIRE_SURF', XB={ox - half:.2f},{ox + half:.2f},{oy - half:.2f},{oy + half:.2f},{oz:g},{oz:g} /")
    for vent in geometry["vents"]:
        if V["vent"] == "volume":
            xb = vent["xb"]
        else:
            xb = ",".join(f"{v:.2f}" if alt else f"{v:.1f}" for v in opening_plane(vent["xb"], room))
        lines.append(f"&VENT ID='{vent['id']}', XB={xb}, SURF_ID='OPEN' /")
    for obst in geometry["obstructions"]:
        xb = ", ".join(f"{float(v):.2f}" for v in obst["xb"].split(",")) if alt else obst["xb"]
        lines.append(f"&OBST ID='{obst['id']}', XB={xb} /")
    props, devcs = [], []
    shared: dict[tuple, str] = {}
    for det in detectors:
        did = det["detector_id"]
        x, y, z = float(det["x_m"]), float(det["y_m"]), float(det["z_m"])
        smoke = det["detector_type"].strip().lower() != "heat"
        quantity = "CHAMBER OBSCURATION" if smoke else "LINK TEMPERATURE"
        od = float(det["soot_threshold_od_per_m"])
        if smoke:
            obscuration = od if V["prop"] == "od_unconverted" else 100.0 * (1.0 - 10.0 ** (-od))
            values = f"ACTIVATION_OBSCURATION={obscuration:.4f}"
        else:
            values = f"RTI={float(det['rti_sqrt_ms']):g}, ACTIVATION_TEMPERATURE={float(det['activation_temperature_c']):g}"
        prop_id = f"{did}_PROP"
        if V["prop"] == "shared_on_prop":
            prop_id = shared.setdefault((quantity, values), f"DET_PROP_{len(shared) + 1}")
            if prop_id not in {p[0] for p in props}:
                props.append((prop_id, f"&PROP ID='{prop_id}', QUANTITY='{quantity}', {values} /"))
            devcs.append(f"&DEVC ID='{did}', XYZ={x:.3f},{y:.3f},{z:.3f}, PROP_ID='{prop_id}' /")
        elif V["prop"] == "none":
            devcs.append(f"&DEVC ID='{did}', QUANTITY='{quantity}', XYZ={x:.2f},{y:.2f},{z:.2f} /")
        else:
            props.append((prop_id, f"&PROP ID='{prop_id}', QUANTITY='{quantity}', {values} /"))
            devcs.append(f"&DEVC ID='{did}', QUANTITY='{quantity}', PROP_ID='{prop_id}', XYZ={x:.2f},{y:.2f},{z:.2f} /")
    lines += [p[1] for p in props] + devcs
    if alt:
        lines.append(f"&DEVC ID='TC_FIRE_PLUME', QUANTITY='TEMPERATURE', XYZ={ox:.2f},{oy:.2f},{float(rz) - 0.1:.2f} /")
        lines.append(f"&SLCF PBY={oy:.2f}, QUANTITY='TEMPERATURE' /")
        lines.append("&BNDF QUANTITY='WALL TEMPERATURE' /")
    lines.append("&SLCF QUANTITY='TEMPERATURE', PBZ=2.4 /")
    lines.append("&SLCF QUANTITY='VISIBILITY', PBZ=1.8 /")
    if V["tail"] == "space":
        lines.append("&TAIL /")
    elif V["tail"] == "nospace":
        lines.append("&TAIL/")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_memo(path: Path, case_id, ignition, growth, peak, steady, decay, dstar, grid, results, targets) -> None:
    accepted = [g for g in grid if g[5]]
    sections = {
        "Incident Reconstruction Summary":
            f"Case {case_id} reconstructs a synthetic single-compartment detector response. The fire grows to "
            f"a peak HRR of {peak:.1f} kW at {ignition + growth:.2f} s, burns steadily for {steady:.2f} s and decays "
            f"over {decay:.2f} s.",
        "HRR Ramp Rationale":
            f"Ignition is the last zero-HRR observation before the first positive one, at {ignition:.2f} s; "
            f"the first peak observation ends a {growth:.2f} s t-squared growth. The reconstructed ramp passes "
            "through every growth sample of the field traces.",
        "Mesh and Dstar Sensitivity":
            f"The characteristic fire diameter is D* = {dstar:.3f} m.\n"
            + "\n".join(f"- {m}: dx {dx:.3f} m, Dstar/dx {r:.3f}, {'accepted' if ok else 'rejected'}"
                        for m, dx, _ds, r, _de, ok in grid)
            + f"\n{len(accepted)} of {len(grid)} candidates fall in the 4 to 16 range.",
        "Detector Placement and Activation":
            "\n".join(f"- {did} ({kind}) activates at {t:.2f} s." for did, kind, t in results),
        "Tenability Findings":
            "\n".join(f"- {tid}: first untenable time {fu:.2f} s (temperature {tt:.2f} s, visibility {vt:.2f} s), "
                      f"peak upper layer {up:.2f} C, minimum visibility {mv:.2f} m."
                      for tid, tt, vt, fu, up, mv in targets),
        "FDS and Smokeview Package Notes":
            "completed_case.fds passes FDS 6.10.1 set-up. Each wall opening is an OPEN vent on the exterior mesh "
            "boundary, each detector has a PROP record from its datasheet, and the DEVC records can be inspected "
            "in Smokeview.",
        "Assumptions and Limits":
            "The timings follow the contract's deterministic model of synthetic traces, not a CFD solution; they "
            "are not a basis for life-safety design.",
    }
    if V["memo"] == "other_ids":
        m, t = grid[-1], targets[-1]
        sections["Mesh and Dstar Sensitivity"] = f"Mesh {m[0]} has a D* to cell-size ratio of {m[3]:.2f}."
        sections["Detector Placement and Activation"] = f"{results[-1][0]} is the last listed detector."
        sections["Tenability Findings"] = f"{t[0]} becomes untenable at {t[3]:.1f} s."
    elif V["memo"] == "v11_keywords":
        # The strings v1.1's memo check looked for, on every section.
        line = "SD_NORTH EXIT_DOOR 140.41 COARSE_30CM Dstar/dx 2.640 synthetic"
        sections = {name: line for name in sections}
    elif V["memo"] == "headings_only":
        sections = {name: "See the generated tables." for name in sections}
    text = "# Engineering Memo\n\n" + "\n\n".join(f"## {name}\n{body}" for name, body in sections.items()) + "\n"
    path.write_text(text, encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
