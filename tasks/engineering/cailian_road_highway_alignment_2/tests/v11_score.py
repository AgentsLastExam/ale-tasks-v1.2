"""v1.1 scoring from main.py (rdi-berkeley/agents-last-exam 2e91edd): its constants (lines 34-56),
_score_from_verifier (129-264) and _score_native_road (284-324), with the audit fixes: floating-point
margins on the design limits, a continuity hard gate on the traced route, and TSV heights compared
on every row. The rubric weights are unchanged."""

import math


# Control points from the submission
START_X, START_Y, START_Z = -52093.6660, -5836.2683, 5.5
END_X, END_Y, END_Z = -50855.6202, -4142.4687, 5.3
CONTROL_POINT_TOLERANCE = 0.5  # metres

# Design constraints
MIN_CURVE_RADIUS = 85.0
MIN_SPIRAL_LENGTH = 25.0
MIN_TOTAL_LENGTH = 1800.0
MAX_TOTAL_LENGTH = 2400.0

# Admin hard gates
MIN_CURVE_COUNT = 2
MIN_PATH_OVER_CHORD = 1.05

# Scoring constants
PASS_THRESHOLD = 70
VERTICAL_TOLERANCE = 0.2  # metres
STATION_INTERVAL_TOLERANCE = 0.5  # metres

# Floating-point margins: Road recomputes radii from ~5e4 m coordinates (one step 7.3e-12 m).
LIMIT_MARGIN = 1e-6  # metres
RATIO_MARGIN = 1e-9

# Continuity of the traced route: consecutive elements join end to end and tangentially.
MAX_JOINT_GAP = 0.001  # metres
MAX_JOINT_TURN = 0.1  # degrees

CHORD_LENGTH = math.sqrt(
    (END_X - START_X) ** 2 + (END_Y - START_Y) ** 2
)


def _score_from_verifier(vr: dict) -> dict:
    """Compute the 0-100 score from the verifier JSON result.

    Returns a dict with subscores and the final total.
    """
    result = {
        "hard_gate_failures": [],
        "curve_subscore": 0.0,
        "spiral_subscore": 0.0,
        "vertical_subscore": 0.0,
        "formatting_subscore": 0.0,
        "submitter_total": 0.0,
        "admin_gates_passed": True,
        "final_score": 0.0,
    }

    ainfo = vr.get("alignment_info")
    pinfo = vr.get("profile_info")
    tsv_headers = vr.get("tsv_headers", [])
    tsv_row_count = vr.get("tsv_row_count", 0)
    surface_elevations = vr.get("surface_elevations", [])

    # --- Submitter hard gates 1-6 ---

    # Gate 1: alignment.dwg must contain an Alignment object
    if not ainfo:
        result["hard_gate_failures"].append("gate_1_no_alignment")
        result["final_score"] = 0.0
        return result

    # Gate 2: alignment_metrics.tsv must exist with required columns
    required_cols = ["Station", "X", "Y", "Z"]
    if not vr.get("tsv_exists") or tsv_headers != required_cols:
        result["hard_gate_failures"].append("gate_2_tsv_missing_or_bad_columns")
        result["final_score"] = 0.0
        return result

    # Gate 3: start point within tolerance
    sx, sy = ainfo.get("start_x"), ainfo.get("start_y")
    if sx is None or sy is None:
        result["hard_gate_failures"].append("gate_3_start_point_missing")
        result["final_score"] = 0.0
        return result
    start_dist = math.sqrt((sx - START_X) ** 2 + (sy - START_Y) ** 2)
    if start_dist > CONTROL_POINT_TOLERANCE:
        result["hard_gate_failures"].append(
            f"gate_3_start_point_too_far({start_dist:.3f}m)"
        )
        result["final_score"] = 0.0
        return result

    # Gate 4: end point within tolerance
    ex, ey = ainfo.get("end_x"), ainfo.get("end_y")
    if ex is None or ey is None:
        result["hard_gate_failures"].append("gate_4_end_point_missing")
        result["final_score"] = 0.0
        return result
    end_dist = math.sqrt((ex - END_X) ** 2 + (ey - END_Y) ** 2)
    if end_dist > CONTROL_POINT_TOLERANCE:
        result["hard_gate_failures"].append(
            f"gate_4_end_point_too_far({end_dist:.3f}m)"
        )
        result["final_score"] = 0.0
        return result

    # Gate 5: total length in [1800, 2400]
    total_length = ainfo.get("length", 0.0)
    if total_length < MIN_TOTAL_LENGTH - LIMIT_MARGIN or total_length > MAX_TOTAL_LENGTH + LIMIT_MARGIN:
        result["hard_gate_failures"].append(
            f"gate_5_length_out_of_range({total_length:.1f}m)"
        )
        result["final_score"] = 0.0
        return result

    # Gate 6: at least one Profile associated with the alignment
    pinfo = vr.get("profile_info")
    if not pinfo or pinfo.get("count", 0) < 1:
        result["hard_gate_failures"].append("gate_6_no_profile")
        result["final_score"] = 0.0
        return result

    # Continuity gate: no gaps or angle points between consecutive elements
    gap = ainfo.get("max_joint_gap_m")
    turn = ainfo.get("max_joint_turn_deg")
    station_gap = ainfo.get("max_station_gap_m")
    if gap is None or turn is None or station_gap is None or not (
        gap <= MAX_JOINT_GAP and station_gap <= MAX_JOINT_GAP and turn <= MAX_JOINT_TURN
    ):
        result["hard_gate_failures"].append(
            f"gate_continuity(gap={gap}, station_gap={station_gap}, turn_deg={turn})"
        )
        result["final_score"] = 0.0
        return result

    # --- Admin hard gates 7-8 ---

    n_curves = ainfo.get("n_curves", 0)
    if n_curves < MIN_CURVE_COUNT:
        result["hard_gate_failures"].append(
            f"admin_gate_7_curve_count({n_curves})"
        )
        result["admin_gates_passed"] = False

    path_over_chord = total_length / CHORD_LENGTH if CHORD_LENGTH > 0 else 0
    if path_over_chord < MIN_PATH_OVER_CHORD - RATIO_MARGIN:
        result["hard_gate_failures"].append(
            f"admin_gate_8_path_over_chord({path_over_chord:.4f})"
        )
        result["admin_gates_passed"] = False

    # --- Subscores ---

    # 1a. Curve radii (20 points)
    curves = ainfo.get("curves", [])
    if n_curves < 2:
        result["curve_subscore"] = 0.0
    else:
        radii = [curve.get("radius", 0) for curve in curves]
        passing = sum(radius >= MIN_CURVE_RADIUS - LIMIT_MARGIN for radius in radii)
        result["min_curve_radius_m"] = min(radii, default=0)
        result["curves_below_minimum"] = n_curves - passing
        result["curve_subscore"] = 20.0 * passing / n_curves

    # 1b. Spiral lengths (20 points)
    spirals = ainfo.get("spirals", [])
    n_spirals = len(spirals)
    if n_spirals == 0:
        result["spiral_subscore"] = 20.0  # spirals optional
    else:
        lengths = [spiral.get("length", 0) for spiral in spirals]
        passing = sum(length >= MIN_SPIRAL_LENGTH - LIMIT_MARGIN for length in lengths)
        result["min_spiral_length_m"] = min(lengths)
        result["spirals_below_minimum"] = n_spirals - passing
        result["spiral_subscore"] = 20.0 * passing / n_spirals

    # 2. Vertical profile (40 points) — computed in evaluate() with TSV data

    # 3. Formatting (20 points)
    header_score = 10.0 if tsv_headers == required_cols else 0.0
    result["formatting_subscore"] = header_score
    # Station interval check deferred to evaluate() where we have TSV data

    result["submitter_total"] = (
        result["curve_subscore"]
        + result["spiral_subscore"]
        + result["vertical_subscore"]
        + result["formatting_subscore"]
    )

    if not result["admin_gates_passed"]:
        result["final_score"] = 0.0
    else:
        result["final_score"] = result["submitter_total"]

    return result


def _score_native_road(vr: dict) -> dict:
    """Score independently reopened Road geometry with the original weights."""
    result = _score_from_verifier(vr)
    if vr.get("error") or not vr.get("native_road_verified"):
        result["hard_gate_failures"].append("native_road_verification_failed")
    if result["hard_gate_failures"]:
        result["final_score"] = 0.0
        return result
    rows = vr.get("tsv_rows", [])
    elevations = vr.get("surface_elevations", [])
    if len(rows) < 3 or len(rows) != len(elevations):
        result["hard_gate_failures"].append("native_surface_samples_missing")
        result["final_score"] = 0.0
        return result
    try:
        stations = [float(row["Station"]) for row in rows]
        heights = [float(row["Z"]) for row in rows]
        if not all(math.isfinite(value) for value in stations + heights + elevations):
            raise ValueError("nonfinite samples")
    except (KeyError, TypeError, ValueError):
        result["hard_gate_failures"].append("invalid_native_samples")
        result["final_score"] = 0.0
        return result
    errors = [abs(actual - expected) for actual, expected in zip(heights, elevations)]
    matches = sum(error <= VERTICAL_TOLERANCE for error in errors)
    result["tsv_z_mismatches"] = len(rows) - matches
    result["tsv_max_z_error_m"] = max(errors)
    result["vertical_subscore"] = 40.0 * matches / len(rows)
    result["tsv_max_regular_interval_error_m"] = max(
        abs(current - previous - 20.0)
        for previous, current in zip(stations[:-2], stations[1:-1])
    )
    interval_ok = result["tsv_max_regular_interval_error_m"] <= STATION_INTERVAL_TOLERANCE
    result["formatting_subscore"] += 10.0 if interval_ok else 0.0
    result["submitter_total"] = sum(
        result[key]
        for key in (
            "curve_subscore", "spiral_subscore", "vertical_subscore", "formatting_subscore"
        )
    )
    result["final_score"] = result["submitter_total"]
    return result

