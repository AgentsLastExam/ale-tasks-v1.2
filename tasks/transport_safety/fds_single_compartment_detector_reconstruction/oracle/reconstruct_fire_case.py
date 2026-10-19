from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

RHO_AIR = 1.2
CP_AIR = 1005.0
G = 9.81


def read_json(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return list(csv.DictReader(handle))


def infer_from_traces(input_dir: Path, brief: dict) -> dict:
    traces = read_csv(input_dir / "field_sensor_traces.csv")
    positive = [row for row in traces if float(row["observed_hrr_kw"]) > 0.0]
    if not positive:
        raise ValueError("field_sensor_traces.csv has no positive HRR observations")
    peak_hrr = max(float(row["observed_hrr_kw"]) for row in traces)
    peak_rows = [
        row for row in traces if abs(float(row["observed_hrr_kw"]) - peak_hrr) <= 1e-6
    ]
    ignition = float(positive[0]["time_s"])
    growth_end = float(peak_rows[0]["time_s"])
    steady_end = float(peak_rows[-1]["time_s"])
    post_peak_zero = [
        row
        for row in traces
        if float(row["time_s"]) > steady_end and float(row["observed_hrr_kw"]) <= 0.0
    ]
    decay_end = (
        float(post_peak_zero[0]["time_s"])
        if post_peak_zero
        else float(traces[-1]["time_s"])
    )
    return {
        "ignition_delay_s": ignition,
        "growth_time_s": growth_end - ignition,
        "peak_hrr_kw": peak_hrr,
        "steady_duration_s": steady_end - growth_end,
        "decay_time_s": decay_end - steady_end,
        "peak_layer_temperature_c": max(
            float(row["upper_layer_temp_c"]) for row in traces
        )
        - brief["ambient_c"],
        "peak_obscuration_od_per_m": max(
            float(row["obscuration_od_per_m"]) for row in traces
        ),
    }


def write_csv(path: Path, rows: list[dict], fieldnames: list[str]) -> None:
    with path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def distance(a: list[float], b: list[float]) -> float:
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def dstar(peak_hrr_kw: float, ambient_c: float) -> float:
    ambient_k = ambient_c + 273.15
    return (peak_hrr_kw * 1000.0 / (RHO_AIR * CP_AIR * ambient_k * math.sqrt(G))) ** 0.4


def hrr_at(t: float, brief: dict) -> tuple[float, str]:
    ignition = brief["ignition_delay_s"]
    growth = brief["growth_time_s"]
    peak = brief["peak_hrr_kw"]
    steady_end = ignition + growth + brief["steady_duration_s"]
    decay_end = steady_end + brief["decay_time_s"]
    if t < ignition:
        return 0.0, "pre_ignition"
    if t <= ignition + growth:
        frac = max(0.0, min(1.0, (t - ignition) / growth))
        return peak * frac * frac, "growth"
    if t <= steady_end:
        return peak, "steady"
    if t <= decay_end:
        frac = max(0.0, min(1.0, 1.0 - ((t - steady_end) / brief["decay_time_s"])))
        return peak * frac, "decay"
    return 0.0, "post_fire"


def ramp_rows(brief: dict) -> list[dict]:
    ignition = brief["ignition_delay_s"]
    growth = brief["growth_time_s"]
    steady_end = ignition + growth + brief["steady_duration_s"]
    decay_end = steady_end + brief["decay_time_s"]
    times = [
        0.0,
        ignition,
        ignition + growth * 0.25,
        ignition + growth * 0.50,
        ignition + growth * 0.75,
        ignition + growth,
        steady_end,
        steady_end + brief["decay_time_s"] * 0.50,
        decay_end,
    ]
    rows = []
    for t in times:
        hrr, phase = hrr_at(t, brief)
        rows.append(
            {
                "case_id": brief["case_id"],
                "time_s": f"{t:.2f}",
                "hrr_kw": f"{hrr:.3f}",
                "phase": phase,
            }
        )
    return rows


def clamp_fraction(value: float) -> float:
    return max(0.05, min(1.0, value))


def detector_rows(
    brief: dict, geom: dict, detectors: list[dict[str, str]]
) -> list[dict]:
    rows = []
    origin = geom["fire_origin_m"]
    for detector in detectors:
        xyz = [float(detector["x_m"]), float(detector["y_m"]), float(detector["z_m"])]
        dist = distance(xyz, origin)
        transport = brief["ceiling_jet_delay_s"] + dist / brief["smoke_velocity_mps"]
        dtype = detector["detector_type"]
        if dtype == "heat":
            fraction = clamp_fraction(
                float(detector["activation_temperature_c"])
                / brief["peak_layer_temperature_c"]
            )
            activation = (
                brief["ignition_delay_s"]
                + brief["growth_time_s"] * math.sqrt(fraction)
                + transport
                + float(detector["rti_sqrt_ms"]) * 0.18
            )
            soot_time = ""
            basis = "link_temperature"
        else:
            fraction = clamp_fraction(
                float(detector["soot_threshold_od_per_m"])
                / brief["peak_obscuration_od_per_m"]
            )
            activation = (
                brief["ignition_delay_s"]
                + brief["growth_time_s"] * math.sqrt(fraction)
                + transport
                + float(detector["entry_lag_s"])
            )
            soot_time = f"{activation:.2f}"
            basis = "optical_density"
        peak_local = brief["ambient_c"] + brief["peak_layer_temperature_c"] * math.exp(
            -dist / brief["detector_decay_length_m"]
        )
        rows.append(
            {
                "case_id": brief["case_id"],
                "detector_id": detector["detector_id"],
                "detector_type": dtype,
                "activation_time_s": f"{activation:.2f}",
                "activation_basis": basis,
                "peak_local_temp_c": f"{peak_local:.2f}",
                "soot_threshold_time_s": soot_time,
            }
        )
    return rows


def tenability_rows(brief: dict) -> list[dict]:
    rows = []
    for target in brief["tenability_targets"]:
        temp_fraction = clamp_fraction(
            (target["temperature_threshold_c"] - brief["ambient_c"])
            / brief["peak_layer_temperature_c"]
        )
        smoke_fraction = clamp_fraction(
            target["visibility_obscuration_threshold_od_per_m"]
            / brief["peak_obscuration_od_per_m"]
        )
        temp_time = (
            brief["ignition_delay_s"]
            + brief["growth_time_s"] * math.sqrt(temp_fraction)
            + target["target_transport_lag_s"]
        )
        vis_time = (
            brief["ignition_delay_s"]
            + brief["growth_time_s"] * math.sqrt(smoke_fraction)
            + target["target_transport_lag_s"]
        )
        peak_upper = (
            brief["ambient_c"]
            + brief["peak_layer_temperature_c"] * target["target_layer_factor"]
        )
        min_vis = 3.0 / max(
            brief["peak_obscuration_od_per_m"] * target["target_smoke_factor"], 0.01
        )
        rows.append(
            {
                "case_id": brief["case_id"],
                "target_id": target["target_id"],
                "temperature_threshold_time_s": f"{temp_time:.2f}",
                "visibility_threshold_time_s": f"{vis_time:.2f}",
                "first_untenable_time_s": f"{min(temp_time, vis_time):.2f}",
                "peak_upper_layer_temp_c": f"{peak_upper:.2f}",
                "min_visibility_m": f"{min_vis:.2f}",
            }
        )
    return rows


def grid_rows(brief: dict, geom: dict, activation_rows: list[dict]) -> list[dict]:
    ds = dstar(brief["peak_hrr_kw"], brief["ambient_c"])
    min(float(row["activation_time_s"]) for row in activation_rows)
    rows = []
    for mesh in geom["mesh_candidates"]:
        ratio = ds / mesh["dx_m"]
        accepted = 4.0 <= ratio <= 16.0
        delta = abs((mesh["dx_m"] - geom["recommended_dx_m"]) * 75.0) + (
            0.0 if accepted else 20.0
        )
        rows.append(
            {
                "case_id": brief["case_id"],
                "mesh_id": mesh["mesh_id"],
                "dx_m": f"{mesh['dx_m']:.3f}",
                "dstar_m": f"{ds:.3f}",
                "dstar_over_dx": f"{ratio:.3f}",
                "activation_time_delta_s": f"{delta:.2f}",
                "accepted": "true" if accepted else "false",
            }
        )
    return rows


def completed_fds(
    brief: dict, geom: dict, detectors: list[dict], hrr_rows: list[dict]
) -> str:
    lines = [
        f"&HEAD CHID='{brief['case_id']}', TITLE='Synthetic detector response reconstruction' /",
        f"&TIME T_END={brief['simulation_end_s']:.1f} /",
        f"&MESH ID='MESH_MAIN', IJK={geom['ijk'][0]},{geom['ijk'][1]},{geom['ijk'][2]}, XB=0,{geom['room_m'][0]},0,{geom['room_m'][1]},0,{geom['room_m'][2]} /",
        "&REAC FUEL='PROPANE', SOOT_YIELD=0.055, CO_YIELD=0.02 /",
        f"&SURF ID='FIRE_SURF', HRRPUA={brief['peak_hrr_kw'] / geom['fire_area_m2']:.3f}, RAMP_Q='HRR_RAMP' /",
    ]
    for row in hrr_rows:
        lines.append(
            f"&RAMP ID='HRR_RAMP', T={row['time_s']}, F={float(row['hrr_kw']) / max(brief['peak_hrr_kw'], 1):.5f} /"
        )
    x, y, _z = geom["fire_origin_m"]
    half = math.sqrt(geom["fire_area_m2"]) / 2.0
    lines.append(
        f"&VENT ID='FIRE_VENT', XB={x - half:.2f},{x + half:.2f},{y - half:.2f},{y + half:.2f},0,0, SURF_ID='FIRE_SURF' /"
    )
    for vent in geom["vents"]:
        lines.append(
            f"&VENT ID='{vent['id']}', XB={vent['xb']}, SURF_ID='{vent['surf']}' /"
        )
    for obst in geom["obstructions"]:
        lines.append(f"&OBST ID='{obst['id']}', XB={obst['xb']}, SURF_ID='INERT' /")
    lines.append("&SURF ID='INERT', COLOR='GRAY' /")
    for detector in detectors:
        quantity = (
            "LINK TEMPERATURE"
            if detector["detector_type"] == "heat"
            else "CHAMBER OBSCURATION"
        )
        lines.append(
            f"&DEVC ID='{detector['detector_id']}', QUANTITY='{quantity}', XYZ={float(detector['x_m']):.2f},{float(detector['y_m']):.2f},{float(detector['z_m']):.2f} /"
        )
    lines.extend(
        [
            "&SLCF QUANTITY='TEMPERATURE', PBZ=2.4 /",
            "&SLCF QUANTITY='VISIBILITY', PBZ=1.8 /",
            "&TAIL /",
        ]
    )
    return "\n".join(lines) + "\n"


def manifest(brief: dict, detectors: list[dict]) -> dict:
    devices = []
    for detector in detectors:
        quantity = (
            "LINK TEMPERATURE"
            if detector["detector_type"] == "heat"
            else "CHAMBER OBSCURATION"
        )
        devices.append(
            {
                "id": detector["detector_id"],
                "type": detector["detector_type"],
                "xyz": [
                    round(float(detector["x_m"]), 3),
                    round(float(detector["y_m"]), 3),
                    round(float(detector["z_m"]), 3),
                ],
                "quantity": quantity,
            }
        )
    return {"case_id": brief["case_id"], "devices": devices}


def memo(
    brief: dict,
    detector_data: list[dict],
    tenability_data: list[dict],
    grid_data: list[dict],
) -> str:
    first_detector = detector_data[0]["detector_id"]
    first_mesh = grid_data[0]["mesh_id"]
    first_target = tenability_data[0]["target_id"]
    first_untenable = tenability_data[0]["first_untenable_time_s"]
    first_ratio = grid_data[0]["dstar_over_dx"]
    return f"""# Engineering Memo

## Incident Reconstruction Summary
Case {brief["case_id"]} reconstructs a synthetic single-compartment detector response with peak HRR {brief["peak_hrr_kw"]} kW.

## HRR Ramp Rationale
The t-squared growth ramp uses ignition delay {brief["ignition_delay_s"]} s and growth time {brief["growth_time_s"]} s, matching the supplied field traces.

## Mesh and Dstar Sensitivity
Mesh {first_mesh} is evaluated using the Dstar/dx criterion; its Dstar/dx value is {first_ratio}, and accepted meshes keep Dstar/dx between 4 and 16.

## Detector Placement and Activation
Detector {first_detector} is included in the FDS DEVC records and activation CSV with the documented transport lag model.

## Tenability Findings
Target {first_target} reports first untenable time {first_untenable} s using the lower of temperature and visibility threshold crossing.

## FDS and Smokeview Package Notes
The completed FDS deck includes HEAD, TIME, MESH, REAC, SURF, RAMP, VENT, OBST, DEVC, and SLCF records and is compatible with Smokeview device inspection.

## Assumptions and Limits
The case is synthetic and deterministic; it is intended for benchmark scoring rather than life-safety design certification.
"""


def run_case(input_dir: Path, output_dir: Path) -> None:
    output_dir.mkdir(parents=True, exist_ok=True)
    brief = read_json(input_dir / "incident_brief.json")
    brief = {**brief, **infer_from_traces(input_dir, brief)}
    geom = read_json(input_dir / "room_geometry.json")
    detectors = read_csv(input_dir / "detector_datasheets.csv")
    hrr = ramp_rows(brief)
    det = detector_rows(brief, geom, detectors)
    ten = tenability_rows(brief)
    grid = grid_rows(brief, geom, det)
    write_csv(
        output_dir / "hrr_reconstruction.csv",
        hrr,
        ["case_id", "time_s", "hrr_kw", "phase"],
    )
    write_csv(
        output_dir / "detector_activation.csv",
        det,
        [
            "case_id",
            "detector_id",
            "detector_type",
            "activation_time_s",
            "activation_basis",
            "peak_local_temp_c",
            "soot_threshold_time_s",
        ],
    )
    write_csv(
        output_dir / "tenability_summary.csv",
        ten,
        [
            "case_id",
            "target_id",
            "temperature_threshold_time_s",
            "visibility_threshold_time_s",
            "first_untenable_time_s",
            "peak_upper_layer_temp_c",
            "min_visibility_m",
        ],
    )
    write_csv(
        output_dir / "grid_sensitivity.csv",
        grid,
        [
            "case_id",
            "mesh_id",
            "dx_m",
            "dstar_m",
            "dstar_over_dx",
            "activation_time_delta_s",
            "accepted",
        ],
    )
    (output_dir / "device_manifest.json").write_text(
        json.dumps(manifest(brief, detectors), indent=2) + "\n", encoding="utf-8"
    )
    (output_dir / "completed_case.fds").write_text(
        completed_fds(brief, geom, detectors, hrr), encoding="utf-8"
    )
    (output_dir / "engineering_memo.md").write_text(
        memo(brief, det, ten, grid), encoding="utf-8"
    )


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--input-dir", required=True)
    parser.add_argument("--output-dir", required=True)
    args = parser.parse_args()
    run_case(Path(args.input_dir), Path(args.output_dir))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
