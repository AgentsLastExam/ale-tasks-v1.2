"""Score the products one run of the submitted reduce_visit.py left, visit by visit.

v1.1's rubric (scripts/score_outputs.py at 2e91edd), with its items and weights, against
references rebuilt from the generator's truth (tests/assets/reference/<visit>/):

| item | points | rule |
|---|---|---|
| source_catalog.csv header | 5 | exactly source_id,x,y,ra_deg,dec_deg,flux_e_s,mag_ab,snr,sharpness,flags |
| alignment_solution.csv header | 5 | exactly exposure_id,dx_pix,dy_pix,rms_pix,matched_sources |
| drizzled_image.csv | 12 / 6 | 72 rows of 72 finite numbers; RMSE over all pixels <= the visit's full / partial line |
| detection | 16 x completeness | reference stars matched within 1 px, one to one |
| centroids | 10 / 5 | median position error <= CENTROID_FULL / CENTROID_PARTIAL px |
| flux | 10 / 5 | median relative error <= 0.08 / 0.16 |
| magnitude | 8 / 4 | median error <= 0.06 / 0.12 mag |
| sky position | 8 / 4 | median error <= 0.04 / 0.08 arcsec (RA difference x cos(dec0), Dec difference) |
| alignment | 10 / 5 | every exposure, one sign for the visit, max error <= 0.08 / 0.18 px |
| QC cosmic rays, hot pixels | 3 + 3 | the DQ-bit totals exactly |
| QC num_sources | 3 | equals the catalog's own number of rows |
| QC astrometric RMS | 3 | agrees with the RMS recomputed from the delivered catalog (below) |
| QC declared values | 4 | aperture 3, pixfrac 0.8, final scale = the context's, visit_id, filter, background |
| report | 6 | 1.5 per phrase: calacs-style, AstroDrizzle-style, astrometric RMS, cosmic ray(s) |

Changes from v1.1, each from the audit: the four medians run over every reference star, an
unmatched star counting as a failure (v1.1: matched stars only, so a catalog of the twelve
anchor stars kept full photometry credit); the five source items (52 points) are multiplied by
min(1, purity / PURITY_MIN), purity being the share of catalog rows that match a star (v1.1 had
no purity term: a row at every pixel scored 1.0); num_sources is checked against the catalog
itself (v1.1: within 1 of the reference count); the image must be complete and finite and the
RMSE runs over all pixels (v1.1's nanmean passed one finite pixel), against a reference mosaic
drizzled from the noiseless truth with the DQ-masked exposure-time weights a correct reducer
uses, with per-visit lines (v1.1: 8 / 25 e-/s everywhere): the RMSE that the same noiseless
truth gives when every exposure is drizzled 0.10 px (full) or 0.25 px (partial) off on both
axes (assets/reference/<visit>/image_lines.json; 10.8-12.7 and 27.0-28.5 e-/s), because a
correct 3x3-median cosmic-ray repair sits at 8.0 e-/s on the undersampled F475W visit while
whole-pixel shifts give 13-26; the declared astrometric RMS must agree with the verifier's recomputation from the
delivered catalog (v1.1 compared it with an unmeasured constant 0.031): the RMS, over the
anchors whose projected mosaic position (the visit's tangent-plane mapping,
x = 36 + (ra - ra0) cos(dec0) / s, y = 36 + (dec - dec0) / s) has a catalog row within 1 px,
of the distance to that nearest row, within max(RMS_ABS_TOL, RMS_REL_TOL x the recomputed
value); the sky error multiplies the RA difference by cos(dec0) (v1.1 did not, harmless at its
Dec of 2 deg but 1.65x at Dec +52.8); the declared values also include the final scale,
visit_id and filter, and background_median_e_s within BACKGROUND_TOL e-/s of the truth's (the
median of the reference mosaic: -0.0003, 0.0040 and 0.0286 e-/s; a reduction that skips bias,
dark and flat reports 0.22-0.34); the visit's points are divided by 106 instead of being capped
at 100. A visit without one of its five files scores 0, as in v1.1. A file that cannot be parsed
(also a value Python cannot hold: an integer beyond float or of more than 4300 digits, JSON
nested past the recursion limit, a CSV field over 131072 characters) fails the items that read it
and nothing else (v1.1: the visit scored 0); files are UTF-8 with
or without a byte-order mark, any line endings; a mosaic row that ends with a comma (one empty
trailing field) is read as its 72 values. Matching is one to one, nearest pair first
(v1.1: greedy in reference order).
"""
from __future__ import annotations

import csv
import io
import json
import math
import re
import unicodedata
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
    return header, [dict(zip(header, (cell.strip() for cell in row))) for row in rows[1:]]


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


def report_points(text: str) -> float:
    normalized = "".join(" " if unicodedata.category(c) == "Pd" or c in "­−" else c for c in text.casefold())
    normalized = " ".join(normalized.split())
    phrases = (r"calacs style", r"astrodrizzle style", r"astrometric rms", r"cosmic rays?")
    return sum(1.5 for p in phrases if re.search(rf"(?<!\w){p}(?!\w)", normalized))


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
                   background=float(qc["background_median_e_s"]))


@dataclass
class VisitScore:
    points: float = 0.0
    items: dict = field(default_factory=dict)
    notes: list = field(default_factory=list)

    def add(self, name: str, pts: float, **detail):
        self.points += pts
        self.items[name] = {"points": round(pts, 4), **detail}


def score_visit(files: dict[str, bytes | None], ref: Reference) -> VisitScore:
    out = VisitScore()
    missing = [n for n in REQUIRED_VISIT_FILES if files.get(n) is None]
    if missing:
        out.notes.append(f"missing or unreadable: {missing}")
        return out

    # source catalog
    rows, header = None, None
    try:
        header, rows = parse_table(files["source_catalog.csv"])
    except ParseError as exc:
        out.notes.append(f"source_catalog.csv: {exc}")
    out.add("source_schema", 5.0 if header == SOURCE_FIELDS else 0.0, header=[echo(h) for h in header[:20]] if header else header)
    cat_xy, cat_vals, bad_rows = [], [], 0
    for row in rows or []:
        try:
            vals = {k: float(row[k]) for k in ("x", "y", "ra_deg", "dec_deg", "flux_e_s", "mag_ab")}
        except (KeyError, TypeError, ValueError):
            vals = None
        if vals is None or not all(math.isfinite(v) for v in vals.values()):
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
    err = {"xy": [math.inf] * n_ref, "flux": [math.inf] * n_ref, "mag": [math.inf] * n_ref, "sky": [math.inf] * n_ref}
    for i, j, d in pairs:
        v, s = cat_vals[i], ref.sources[j]
        err["xy"][j] = d
        err["flux"][j] = abs(v["flux_e_s"] - s["flux"]) / s["flux"]
        err["mag"][j] = abs(v["mag_ab"] - s["mag"])
        err["sky"][j] = math.hypot((v["ra_deg"] - s["ra"]) * math.cos(math.radians(ref.dec0)) * 3600.0,
                                   (v["dec_deg"] - s["dec"]) * 3600.0)
    med = {k: float(np.median(e)) for k, e in err.items()}
    out.add("detection", 16.0 * completeness * gate, completeness=round(completeness, 4), purity=round(purity, 4),
            rows=n_rows, matched=len(pairs), reference_stars=n_ref, unparsable_rows=bad_rows)
    out.add("centroids", tiered(med["xy"], CENTROID_FULL, CENTROID_PARTIAL, 10.0) * gate, median_pix=med["xy"])
    out.add("flux", tiered(med["flux"], 0.08, 0.16, 10.0) * gate, median_rel=med["flux"])
    out.add("magnitude", tiered(med["mag"], 0.06, 0.12, 8.0) * gate, median_mag=med["mag"])
    out.add("sky_position", tiered(med["sky"], 0.04, 0.08, 8.0) * gate, median_arcsec=med["sky"])

    # alignment
    header_a, align = None, None
    try:
        header_a, align = parse_table(files["alignment_solution.csv"])
    except ParseError as exc:
        out.notes.append(f"alignment_solution.csv: {exc}")
    out.add("alignment_schema", 5.0 if header_a == ALIGN_FIELDS else 0.0, header=[echo(h) for h in header_a[:20]] if header_a else header_a)
    max_err = math.inf
    if align is not None:
        ids = [r.get("exposure_id") for r in align]
        if len(ids) == len(set(ids)) and set(ids) == set(ref.shifts):
            try:
                by = {r["exposure_id"]: (float(r["dx_pix"]), float(r["dy_pix"])) for r in align}
                errs = [max(abs(sign * by[k][a] - ref.shifts[k][a]) for k in ref.shifts for a in (0, 1)) for sign in (1, -1)]
                if all(math.isfinite(e) for e in errs):
                    max_err = min(errs)
            except (KeyError, TypeError, ValueError):
                pass
    out.add("alignment", tiered(max_err, 0.08, 0.18, 10.0), max_error_pix=max_err)

    # image
    try:
        image = parse_image(files["drizzled_image.csv"])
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
    out.add("qc_num_sources", 3.0 if count is not None and rows is not None and count == n_rows else 0.0, value=echo(qc.get("num_sources")), rows=n_rows)
    recomputed = catalog_anchor_rms(np.array(cat_xy, float).reshape(-1, 2), ref.anchors)
    rms_ok = (rms is not None and recomputed is not None
              and abs(rms - recomputed) <= max(RMS_ABS_TOL, RMS_REL_TOL * recomputed))
    out.add("qc_astrometric_rms", 3.0 if rms_ok else 0.0, value=echo(qc.get("astrometric_rms_pix")), recomputed=recomputed)
    radius, pixfrac, scale, bg = (number(qc.get(k)) for k in ("aperture_radius_pix", "pixfrac", "final_scale_arcsec_per_pix", "background_median_e_s"))
    declared = (radius == 3.0 and pixfrac == 0.8 and scale is not None and abs(scale - ref.pixel_scale) <= 1e-9
                and qc.get("visit_id") == ref.visit and isinstance(qc.get("filter"), str)
                and qc["filter"].strip().upper() == ref.filter.upper()
                and bg is not None and abs(bg - ref.background) <= BACKGROUND_TOL)
    out.add("qc_declared", 4.0 if declared else 0.0, expected_background=ref.background,
            values={k: echo(qc.get(k)) for k in ("aperture_radius_pix", "pixfrac", "final_scale_arcsec_per_pix", "visit_id", "filter", "background_median_e_s")})

    # report
    try:
        text = files["reduction_report.md"].decode("utf-8", errors="ignore")
    except AttributeError:
        text = ""
    out.add("report", report_points(text))
    return out


def reward(visits: dict[str, VisitScore]) -> float:
    total = sum(v.points for v in visits.values()) / (TOTAL_POINTS * len(visits))
    return max(0.0, min(1.0, total))
