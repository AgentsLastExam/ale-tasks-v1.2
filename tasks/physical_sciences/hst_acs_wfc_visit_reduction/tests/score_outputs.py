"""Score independent ACS products on the imported 106-point scale.

Reference stars, not submitted rows, are the denominator for accuracy. Each
measurement retains the imported full/half tolerances; stars with another
centre inside the science aperture count twice for detection and photometry.
The original purity floor applies to all five science items. The single-path
response check in control.py qualifies only the associated items.
"""
from __future__ import annotations

import csv
import io
import json
import math
import re
from collections import Counter
from dataclasses import dataclass, field

import numpy as np

SOURCE_FIELDS = ["source_id", "x", "y", "ra_deg", "dec_deg", "flux_e_s", "mag_ab", "snr", "sharpness", "flags"]
ALIGN_FIELDS = ["exposure_id", "dx_pix", "dy_pix", "rms_pix", "matched_sources"]
REQUIRED_VISIT_FILES = ("drizzled_image.csv", "source_catalog.csv", "alignment_solution.csv",
                        "photometry_qc.json", "reduction_report.md")
TOTAL_POINTS = 106.0
GRID = 72
MATCH_RADIUS_PIX = 1.0
CENTROID_FULL, CENTROID_PARTIAL = 0.22, 0.45
PURITY_MIN = 0.7
RMS_ABS_TOL, RMS_REL_TOL = 0.01, 0.10
BACKGROUND_TOL = 0.05


class ParseError(ValueError):
    pass


def _text(data: bytes) -> str:
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ParseError(f"not UTF-8: {exc}") from exc


def _csv_rows(data: bytes) -> list[list[str]]:
    try:
        return [row for row in csv.reader(io.StringIO(_text(data), newline="")) if any(cell.strip() for cell in row)]
    except csv.Error as exc:  # e.g. a field longer than csv's 131072-character limit
        raise ParseError(f"not CSV: {exc}") from exc


def parse_json(data: bytes):
    """A JSON document, or ParseError for anything json cannot turn into Python values (bad syntax,
    an integer of more than 4300 digits, nesting deeper than the interpreter's recursion limit)."""
    try:
        return json.loads(_text(data))
    except (ValueError, RecursionError) as exc:
        raise ParseError(f"not JSON: {type(exc).__name__}: {str(exc)[:200]}") from exc


def echo(value):
    """A product value as the report shows it: scalars as they are (strings cut to 200
    characters), anything else by its type only."""
    if value is None or isinstance(value, (bool, int, float)):
        return value
    if isinstance(value, str):
        return value[:200]
    return f"<{type(value).__name__}>"


def parse_table(data: bytes) -> tuple[list[str], list[dict[str, str]]]:
    rows = _csv_rows(data)
    if not rows:
        raise ParseError("empty table")
    header = [cell.strip() for cell in rows[0]]
    body = []
    for row in rows[1:]:
        values = dict(zip(header, (cell.strip() for cell in row)))
        if len(row) > len(header):
            values["__extra_cells__"] = ""
        body.append(values)
    return header, body


def parse_image(data: bytes) -> np.ndarray:
    rows = _csv_rows(data)
    rows = [row[:-1] if len(row) == GRID + 1 and not row[-1].strip() else row for row in rows]
    if len(rows) != GRID or any(len(row) != GRID for row in rows):
        raise ParseError(f"expected {GRID} rows of {GRID} values, got {len(rows)} rows"
                         + (f" of {sorted({len(r) for r in rows})} values" if rows else ""))
    try:
        image = np.array([[float(c) for c in row] for row in rows], float)
    except ValueError as exc:
        raise ParseError(f"non-numeric value: {str(exc)[:200]}") from exc
    if not np.isfinite(image).all():
        raise ParseError(f"{int((~np.isfinite(image)).sum())} non-finite pixels")
    return image


def number(value) -> float | None:
    """A finite JSON number (or plain numeric string, as v1.1 accepted); None otherwise."""
    if isinstance(value, bool) or value is None:
        return None
    try:
        out = float(value)
    except (TypeError, ValueError, OverflowError):  # OverflowError: an integer beyond float, 10**400
        return None
    return out if math.isfinite(out) else None


def near(value, expected, tol=1e-6):
    return value is not None and abs(value - expected) <= tol


def report_text(data):
    text = (data or b'').decode('utf-8', errors='replace').casefold()
    return re.sub(r'[‐‑‒–—−]', '-', ' '.join(text.replace('`', '').replace('**', '').split()))


def shift_direction(text: str):
    signs = set()
    for axis, origin, operator, offset in re.findall(
            r"([xy])_mosaic\s*=\s*([xy])_(?:detector|det)\s*([+-])\s*d([xy])(?:_pix)?\b", text):
        if axis != origin or axis != offset:
            return 0
        signs.add(1 if operator == "-" else -1)
    if not signs:
        if re.search(r"detector displacement", text):
            signs.add(1)
        if re.search(r"applied registration shifts?", text):
            signs.add(-1)
    if not signs:
        return None
    return signs.pop() if len(signs) == 1 else 0


def compare_shifts(rows, truth, direction):
    by_id = {row.get('exposure_id'): (number(row.get('dx_pix')), number(row.get('dy_pix'))) for row in rows}
    if (len(by_id) != len(rows) or by_id.keys() != truth.keys() or direction == 0
            or any(None in shift for shift in by_id.values())):
        return math.inf, False, None
    measured = np.array([by_id[key] for key in truth])
    residuals = {sign: sign * measured - list(truth.values()) for sign in (1, -1)}
    errors = {sign: float(np.max(np.abs(delta))) for sign, delta in residuals.items()}
    chosen = direction or min(errors, key=errors.get)
    supported = direction is not None and errors[chosen] < errors[-chosen]
    return errors[chosen], supported, residuals[chosen]


DECIMAL = r"[+-]?(?:\d+(?:\.\d+)?|\.\d+)(?:e[+-]?\d+)?"


def mask_total_ok(text, kind, expected):
    totals = re.findall(rf"{kind} pixels masked\s*[:=]\s*({DECIMAL})", text.replace('_', ' '))
    for match_total in re.finditer(rf"\b(\d+) {kind} pixels\b", text):
        prefix = text[max(0, match_total.start() - 50):match_total.start()]
        suffix = text[match_total.end():match_total.end() + 90]
        if re.search(r"(?:bit|dq|flag)\s*$", prefix) or re.search(r"per exposure|in each exposure", suffix):
            continue
        if re.search(r"over all|total|masked\s*$", prefix) or re.search(r"across|in total", suffix):
            totals.append(match_total[1])
    return all(number(value) == expected for value in totals)


def rms_agrees(value, measured):
    return (measured is not None and value is not None and value >= 0
            and near(value, measured, max(RMS_ABS_TOL, RMS_REL_TOL * measured)))


def report_checks(text, direction_ok, ref, recomputed, qc_rms, n_rows):
    sentences = re.split(r'[.!?]\s+', text)

    def mentions(pattern):
        return re.search(pattern, text) is not None

    def describes(subject, action):
        return any(re.search(subject, clause) and re.search(action, clause) for clause in sentences)

    def agrees(label, expected, tolerance=1e-6, unit=''):
        values = re.findall(rf"\b(?:{label})\s*(?:[:=]|of|is|was)?\s*({DECIMAL}){unit}", text)
        return all(near(number(value), expected, tolerance) for value in values)

    correction = r"subtract|divi[ds]|correct|remov|/\s*flat|debias|flat.fielded|applied|calibrated"
    calibration = (all(describes(word, correction) for word in ("bias", "dark", "flat"))
                   and not mentions(r"(?:skip\w*|omit\w*|no|without) (?:the )?(?:bias|dark|flat)[ -](?:fielding|correction|subtraction)")
                   and not mentions(r"not (?:divide by|subtract|correct for|apply) (?:the )?(?:bias|dark|flat)\b"
                                    r"|(?:bias|dark|flat)(?: corrections?)? (?:was |is |were )?(?:skipped|omitted|not applied)")
                   and agrees(r'bias_level_electrons', ref.bias, .01)
                   and agrees(r'dark_current_electrons_per_s', ref.dark, .0005)
                   and agrees(r'bias(?: level)?', ref.bias, .01, r'\s*(?:e-|electrons)(?!/s)')
                   and agrees(r'dark(?: current)?', ref.dark, .0005, r'\s*(?:e-|electrons)/s')
                   and agrees(r'background_median_e_s|median (?:sky|background)', ref.background, BACKGROUND_TOL))
    coadd = (direction_ok and mentions(r"register|align|anchor|gaia|shift|translat")
             and describes(r"combin|co[ -]?add|deposit|overlap|drops?|resampl|drizzl|stack|averag|project",
                           r"weight|overlap|square|gaussian|kernel|mean|median|pixfrac|averag|rate|footprint")
             and not mentions(r"not (?:align|register|coadd|combine|drizzle) (?:the )?(?:frames|exposures|images)")
             and agrees(r'pixfrac|drop fraction', .8) and agrees(r'aperture radius|aperture_radius_pix', 3.)
             and agrees(r'r', 3., unit=r'\s*(?:px|pix(?:els?)?) (?:circular )?aperture')
             and agrees(r'final_scale_arcsec_per_pix', ref.pixel_scale))
    flagged = r"4096|cosmic[ -]ray|particle hit|\bcr\b|\bdq\b|flagged (?:pixels|samples)"
    masking = (describes(flagged, r"exclud|\bmask(?:ed|ing)?\b|reject|repair|zero weight|omit|discard|ignor|replac|remov|interpolat|veto")
               and not mentions(r"(?:cosmic[ -]rays?|hot pixels|dq pixels) (?:were |are )?not (?:masked|excluded|rejected)"
                                r"|not (?:mask|exclude|reject) (?:the )?(?:cosmic[ -]ray|hot pixel|dq|flagged)"
                                r"|(?:skip\w*|omit\w*|no) (?:dq|cosmic[ -]ray|hot.pixel) masking")
               and mask_total_ok(text, r"cosmic[ -]ray", ref.cr) and mask_total_ok(text, "hot", ref.hot))
    rms_label = r'astrometric[ _]rms(?:_pix)?|(?:gaia|anchor) rms|rms (?:of the separation|against (?:the )?(?:gaia|anchor))|residual scatter'
    rms_values = [value for clause in sentences for value in re.findall(
        rf"(?:{rms_label})(?:[^;:=]{{0,100}}?(?:[:=]|\bis\b|\bwas\b)|\s+)\s*({DECIMAL})", clause)]
    rms_values.extend(re.findall(rf"astrometric rms.{{0,350}}?measured value:\s*({DECIMAL})\s*pix", text))
    rms = (mentions(r"anchor|gaia|astrometric_rms_pix") and agrees(r'(?:final )?source count|num_sources', n_rows)
           and agrees(r'photometry:|catalog(?:ue)?(?: contains)?', n_rows, unit=r'\s+sources\b')
           and not mentions(r'astrometric rms (?:was |is )?not (?:measured|computed|estimated)')
           and (all(rms_agrees(number(value), recomputed) for value in rms_values) if rms_values else
                describes(r'rms|root.mean.square|residual scatter', r'qc|quality control')
                and rms_agrees(qc_rms, recomputed)))
    return dict(calibration=calibration, registration_coadd=coadd, masking=masking, anchor_rms=rms)


def table_score(out, item, header, rows, fields, diagnostics):
    counts = Counter(row.get(fields[0]) for row in rows)
    valid = sum(bool(row.get(fields[0])) and counts[row[fields[0]]] == 1
                and set(row) == set(fields) and diagnostics(row) for row in rows)
    points = 5.0 * valid / len(rows) if rows and header == fields else 0.0
    out.add(item, points, header=[echo(name) for name in header[:20]] if header else header,
            valid_diagnostic_rows=valid, rows=len(rows))


def alignment_diagnostics(row):
    rms, count = number(row.get("rms_pix")), number(row.get("matched_sources"))
    return rms is not None and rms >= 0 and count is not None and count >= 0 and count.is_integer()


def match(cat_xy: np.ndarray, ref_xy: np.ndarray, radius: float = MATCH_RADIUS_PIX):
    """One-to-one matches (catalog index, reference index, distance), nearest pair first."""
    if len(cat_xy) == 0 or len(ref_xy) == 0:
        return []
    d = np.hypot(cat_xy[:, None, 0] - ref_xy[None, :, 0], cat_xy[:, None, 1] - ref_xy[None, :, 1])
    pairs, used_c, used_r = [], set(), set()
    for flat in np.argsort(d, axis=None):
        i, j = divmod(int(flat), d.shape[1])
        if d[i, j] > radius:
            break
        if i in used_c or j in used_r:
            continue
        used_c.add(i); used_r.add(j); pairs.append((i, j, float(d[i, j])))
    return pairs


def catalog_anchor_rms(cat_xy: np.ndarray, anchors: list[tuple[float, float]], radius: float = MATCH_RADIUS_PIX) -> float | None:
    """RMS distance from each anchor's projected position to its nearest catalog row, over the
    anchors whose nearest row lies within ``radius``; None when no anchor has one."""
    good = cat_xy[np.isfinite(cat_xy).all(axis=1)] if len(cat_xy) else cat_xy
    if len(good) == 0:
        return None
    d = [float(np.min(np.hypot(good[:, 0] - ax, good[:, 1] - ay))) for ax, ay in anchors]
    d = [v for v in d if v <= radius]
    return float(np.sqrt(np.mean(np.square(d)))) if d else None


def tiered(value: float, full: float, partial: float, points: float) -> float:
    return points if value <= full else points / 2 if value <= partial else 0.0


@dataclass
class Reference:
    visit: str
    filter: str
    pixel_scale: float
    image: np.ndarray
    sources: list[dict]
    shifts: dict[str, tuple[float, float]]
    cr: int
    hot: int
    ra0: float
    dec0: float
    anchors: list[tuple[float, float]]
    image_full: float
    image_partial: float
    background: float
    zeropoint: float
    bias: float
    dark: float

    @classmethod
    def load(cls, visit: str, files: dict[str, bytes], context: dict, anchors_csv: bytes, image_lines: bytes) -> "Reference":
        _, srcs = parse_table(files["source_catalog.csv"])
        _, align = parse_table(files["alignment_solution.csv"])
        qc = json.loads(_text(files["photometry_qc.json"]))
        image = parse_image(files["drizzled_image.csv"])
        sources = [dict(x=float(r["x"]), y=float(r["y"]), ra=float(r["ra_deg"]), dec=float(r["dec_deg"]),
                        flux=float(r["flux_e_s"]), mag=float(r["mag_ab"])) for r in srcs]
        if not sources or len(align) == 0:
            raise ValueError(f"reference for {visit} has no stars or no exposures")
        _, seeds = parse_table(anchors_csv)
        scale, ra0, dec0 = float(context["pixel_scale_arcsec"]), float(context["ra0_deg"]), float(context["dec0_deg"])
        cosd = math.cos(math.radians(dec0))
        anchors = [(36.0 + (float(r["ra_deg"]) - ra0) * cosd * 3600.0 / scale, 36.0 + (float(r["dec_deg"]) - dec0) * 3600.0 / scale)
                   for r in seeds]
        if not anchors:
            raise ValueError(f"no anchors for {visit}")
        lines = json.loads(_text(image_lines))
        return cls(visit=visit, filter=str(qc["filter"]), pixel_scale=scale, image=image,
                   sources=sources, shifts={r["exposure_id"]: (float(r["dx_pix"]), float(r["dy_pix"])) for r in align},
                   cr=int(qc["cosmic_ray_pixels_masked"]), hot=int(qc["hot_pixels_masked"]), ra0=ra0, dec0=dec0, anchors=anchors,
                   image_full=float(lines["full"]), image_partial=float(lines["partial"]),
                   background=float(qc["background_median_e_s"]), zeropoint=float(context["ab_zeropoint"]),
                   bias=float(context['bias_level_electrons']), dark=float(context['dark_current_electrons_per_s']))


@dataclass
class VisitScore:
    points: float = 0.0
    items: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)

    def add(self, name: str, pts: float, **detail):
        self.points += pts
        self.items[name] = {"points": pts, **detail}


def score_visit(files: dict[str, bytes | None], ref: Reference) -> VisitScore:
    out = VisitScore()
    missing = [n for n in REQUIRED_VISIT_FILES if files.get(n) is None]
    if missing:
        out.notes.append(f"missing or unreadable: {missing}")
    files = {name: files.get(name) or b"" for name in REQUIRED_VISIT_FILES}
    text = report_text(files['reduction_report.md'])
    direction = shift_direction(text)

    # source catalog
    rows, header = None, None
    try:
        header, rows = parse_table(files["source_catalog.csv"])
    except ParseError as exc:
        out.notes.append(f"source_catalog.csv: {exc}")
    table_score(out, "source_schema", header, rows or [], SOURCE_FIELDS,
                lambda row: number(row["snr"]) is not None and number(row["sharpness"]) is not None)
    cat_xy, cat_vals, bad_rows = [], [], 0
    for row in rows or []:
        vals = {key: number(row.get(key)) for key in ("x", "y", "ra_deg", "dec_deg", "flux_e_s", "mag_ab")}
        if vals["x"] is None or vals["y"] is None:
            bad_rows += 1
            cat_xy.append((math.inf, math.inf)); cat_vals.append(None)
            continue
        cat_xy.append((vals["x"], vals["y"])); cat_vals.append(vals)
    n_rows = len(rows or [])
    ref_xy = np.array([(s["x"], s["y"]) for s in ref.sources])
    pairs = match(np.array(cat_xy, float).reshape(-1, 2), ref_xy)
    n_ref = len(ref.sources)
    completeness = len(pairs) / n_ref
    purity = len(pairs) / n_rows if n_rows else 0.0
    gate = min(1.0, purity / PURITY_MIN)
    distances = np.linalg.norm(ref_xy[:, None] - ref_xy[None, :], axis=2)
    np.fill_diagonal(distances, math.inf)
    crowded = distances.min(axis=1) <= 3.0
    weights = 1.0 + crowded
    inconsistent = 0
    err = {"xy": [math.inf] * n_ref, "flux": [math.inf] * n_ref, "mag": [math.inf] * n_ref, "sky": [math.inf] * n_ref}
    for i, j, d in pairs:
        v, s = cat_vals[i], ref.sources[j]
        err["xy"][j] = d
        flux, magnitude = v["flux_e_s"], v["mag_ab"]
        if flux is not None and flux > 0:
            err["flux"][j] = abs(flux - s["flux"]) / s["flux"]
            if near(magnitude, ref.zeropoint - 2.5 * math.log10(flux), 0.01):
                err["mag"][j] = abs(magnitude - s["mag"])
            elif magnitude is not None:
                inconsistent += 1
        if v["ra_deg"] is not None and v["dec_deg"] is not None:
            err["sky"][j] = math.hypot((v["ra_deg"] - s["ra"]) * math.cos(math.radians(ref.dec0)) * 3600.0,
                                       (v["dec_deg"] - s["dec"]) * 3600.0)
    found = np.isfinite(err["xy"])
    anchored = np.linalg.norm(ref_xy[:, None] - np.array(ref.anchors)[None, :], axis=2).min(axis=1) <= MATCH_RADIUS_PIX
    recovery = float(np.average(found, weights=weights))
    reliability = min(gate, len(pairs) / max(1, n_rows - 1))
    out.add("detection", 16.0 * recovery * reliability, completeness=completeness, purity=purity,
            weighted_recovery=recovery, reliability=reliability, unmatched_rows=n_rows - len(pairs),
            crowded_matched=int(sum(found & crowded)), crowded_total=int(sum(crowded)),
            non_anchor_matched=int(sum(found & ~anchored)), non_anchor_total=int(sum(~anchored)),
            rows=n_rows, matched=len(pairs), reference_stars=n_ref, unparsable_rows=bad_rows)
    for item, key, full, partial, points, unit in (
            ("centroids", "xy", CENTROID_FULL, CENTROID_PARTIAL, 10, "pix"),
            ("flux", "flux", 0.08, 0.16, 10, "rel"), ("magnitude", "mag", 0.06, 0.12, 8, "mag"),
            ("sky_position", "sky", 0.04, 0.08, 8, "arcsec")):
        errors = np.asarray(err[key])
        stars = [tiered(value, full, partial, points) for value in errors]
        earned = float(np.average(stars, weights=weights if key in ("flux", "mag") else None))
        measured = errors[np.isfinite(errors)]
        out.add(item, earned * gate, **{"median_" + unit: float(np.median(errors))},
                measured=len(measured), worst_measured=float(measured.max()) if len(measured) else None,
                crowded_full=int(sum((errors <= full) & crowded)), full=int(sum(errors <= full)),
                half=int(sum((errors > full) & (errors <= partial))), lines=[full, partial])
    out.items["magnitude"]["inconsistent"] = inconsistent

    # alignment
    header_a, align = None, None
    try:
        header_a, align = parse_table(files["alignment_solution.csv"])
    except ParseError as exc:
        out.notes.append(f"alignment_solution.csv: {exc}")
    table_score(out, "alignment_schema", header_a, align or [], ALIGN_FIELDS, alignment_diagnostics)
    max_err, direction_ok, _ = compare_shifts(align or [], ref.shifts, direction)
    out.add("alignment", tiered(max_err, 0.08, 0.18, 10.0), max_error_pix=max_err,
            report_sign=direction, lines=[0.08, 0.18])

    # image
    mosaic_background = None
    try:
        image = parse_image(files["drizzled_image.csv"])
        mosaic_background = float(np.median(image))
        rmse = float(np.sqrt(np.mean((image - ref.image) ** 2)))
        out.add("image", tiered(rmse, ref.image_full, ref.image_partial, 12.0), rmse=rmse, lines=[ref.image_full, ref.image_partial])
    except ParseError as exc:
        out.add("image", 0.0, error=str(exc))

    # QC
    try:
        qc = parse_json(files["photometry_qc.json"])
        if not isinstance(qc, dict):
            raise ParseError("photometry_qc.json is not an object")
    except (ParseError, json.JSONDecodeError) as exc:
        qc = {}
        out.notes.append(f"photometry_qc.json: {exc}")
    cr, hot, count, rms = (number(qc.get(k)) for k in ("cosmic_ray_pixels_masked", "hot_pixels_masked", "num_sources", "astrometric_rms_pix"))
    out.add("qc_cosmic_rays", 3.0 if cr is not None and cr == ref.cr else 0.0, value=echo(qc.get("cosmic_ray_pixels_masked")), expected=ref.cr)
    out.add("qc_hot_pixels", 3.0 if hot is not None and hot == ref.hot else 0.0, value=echo(qc.get("hot_pixels_masked")), expected=ref.hot)
    out.add("qc_num_sources", 3.0 if rows and count == n_rows else 0.0, value=echo(qc.get("num_sources")), rows=n_rows)
    recomputed = catalog_anchor_rms(np.array(cat_xy, float).reshape(-1, 2), ref.anchors)
    rms_ok = rms_agrees(rms, recomputed)
    out.add("qc_astrometric_rms", 3.0 if rms_ok else 0.0, value=echo(qc.get("astrometric_rms_pix")), recomputed=recomputed)
    radius, pixfrac, scale, bg = (number(qc.get(k)) for k in ("aperture_radius_pix", "pixfrac", "final_scale_arcsec_per_pix", "background_median_e_s"))
    declared = (near(radius, 3) and near(pixfrac, 0.8) and near(scale, ref.pixel_scale, ref.pixel_scale * 1e-6)
                and qc.get("visit_id") == ref.visit and isinstance(qc.get("filter"), str)
                and qc["filter"].strip().upper() == ref.filter.upper()
                and near(bg, ref.background, BACKGROUND_TOL)
                and (mosaic_background is None or near(bg, mosaic_background, 2 * BACKGROUND_TOL)))
    out.add("qc_declared", 4.0 if declared else 0.0, expected_background=ref.background,
            mosaic_median=mosaic_background,
            values={k: echo(qc.get(k)) for k in ("aperture_radius_pix", "pixfrac", "final_scale_arcsec_per_pix", "visit_id", "filter", "background_median_e_s")})

    # report
    checks = report_checks(text, direction_ok, ref, recomputed, rms, n_rows)
    out.add("report", 1.5 * sum(checks.values()), **checks)
    return out


def reward(visits: dict[str, VisitScore]) -> float:
    total = sum(v.points for v in visits.values()) / (TOTAL_POINTS * len(visits))
    return max(0.0, min(1.0, total))
