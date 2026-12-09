"""Reference products of one visit from its truth (build-time only).

usage: make_reference.py <truth.json> <visit_dir> <out_dir>
Writes <out_dir>/<visit>/{drizzled_image.csv, source_catalog.csv, alignment_solution.csv,
photometry_qc.json, reduction_report.md} and <out_dir>/<visit>/truth_summary.json.

- drizzled_image.csv: the noiseless truth (sky + stars, each exposure's PSF width, true shifts)
  of every exposure, drizzled with square drops, pixfrac 0.8 and the weights a correct reducer
  uses (exposure time where the DQ file flags neither bit, 0 where it flags 4096 or 16) onto
  the 72x72 anchored grid; no cosmic rays, hot pixels or noise.
- source_catalog.csv: every star, at its true fractional position (0-based mosaic pixels),
  RA/Dec from that position (RA = ra0 + (x - 36) s / cos(dec0), Dec = dec0 + (y - 36) s), and
  as flux the star's own light inside the r = 3 px circular aperture of that noiseless mosaic
  (neighbours excluded), mag_ab = zeropoint - 2.5 log10(flux).
- alignment_solution.csv: the true shifts (x_mosaic = x_detector - dx), rms_pix the RMS of the
  anchors' catalogue errors after removing their mean (what a perfect registration leaves).
- photometry_qc.json: counts from the DQ files, tested as bits, and the astrometric RMS as the
  instruction defines it, computed from this catalog (score_outputs.catalog_anchor_rms).
- image_lines.json: the image item's lines, the RMSE of this noiseless truth drizzled with every
  shift 0.10 px (full) and 0.25 px (partial) off on both axes against the reference mosaic.
The closest pair of stars is asserted and recorded (truth_summary.json): the instruction says
close pairs occur down to about 1.9 px (the visible visit's closest pair is 1.908 px apart).
"""
from __future__ import annotations
import csv, json, math, sys
from pathlib import Path
import numpy as np
import genlib as G

def main(truth_path, visit_dir, out_dir):
    T = json.loads(Path(truth_path).read_text())
    visit = Path(visit_dir); ctx = json.loads((visit / "calibration_reference/acs_reference_context.json").read_text())
    name = T["visit"]; out = Path(out_dir) / name; out.mkdir(parents=True, exist_ok=True)
    src = [(s["x"], s["y"], s["flux_total"]) for s in T["sources"]]
    exps = T["exposures"]; shifts = [(e["dx"], e["dy"]) for e in exps]
    asn = {r["exposure_id"]: r for r in csv.DictReader(open(visit / "visit_asn.csv", newline=""))}
    ws = []
    for e in exps:
        dq = np.loadtxt(visit / asn[e["id"]]["dq_file"], delimiter=",", dtype=np.int64)
        ws.append(float(e["t"]) * ((dq & (4096 | 16)) == 0))
    rates = [G.rate_image(src, e["sigma"], e["dx"], e["dy"], T["sky"]) for e in exps]
    mosaic, den = G.drizzle(rates, ws, shifts)
    assert den.min() > 0, "reference mosaic has uncovered pixels"
    xy = np.array([(s[0], s[1]) for s in src])
    dd = np.hypot(xy[:, None, 0] - xy[None, :, 0], xy[:, None, 1] - xy[None, :, 1]); np.fill_diagonal(dd, np.inf)
    min_sep = float(dd.min())
    assert 1.85 <= min_sep, f"closest pair {min_sep:.3f} px, below the instruction's 'about 1.9 px'"
    X = np.array([s[0] for s in src]); Y = np.array([s[1] for s in src])
    own = []
    for k in range(len(src)):
        img = G.drizzle([G.rate_image(src, e["sigma"], e["dx"], e["dy"], 0.0, only=k) for e in exps], ws, shifts)[0]
        own.append(float(G.aperture_flux(img, [X[k]], [Y[k]])[0]))
    own = np.array(own)
    ra, dec = G.sky_coords(X, Y, ctx)
    zp = ctx["ab_zeropoint"]; ttot = sum(e["t"] for e in exps); rn = T["read_noise"]
    order = np.argsort(-own)
    np.savetxt(out / "drizzled_image.csv", mosaic, delimiter=",", fmt="%.6f")
    saved = np.loadtxt(out / "drizzled_image.csv", delimiter=",")
    lines = {}
    for key, d in (("full", 0.10), ("partial", 0.25)):
        off, _ = G.drizzle(rates, ws, [(dx + d, dy + d) for dx, dy in shifts])
        lines[key] = round(float(np.sqrt(np.mean((off - saved) ** 2))), 3)
    lines["basis"] = "RMSE of the noiseless truth drizzled with every shift off by 0.10 / 0.25 px on both axes"
    (out / "image_lines.json").write_text(json.dumps(lines, indent=1) + "\n")
    with open(out / "source_catalog.csv", "w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["source_id", "x", "y", "ra_deg", "dec_deg", "flux_e_s", "mag_ab", "snr", "sharpness", "flags"])
        for k in order:
            f = own[k]; snr = f * ttot / math.sqrt(f * ttot + 28.27 * len(exps) * rn * rn)
            peak = mosaic[int(round(Y[k])), int(round(X[k]))] - T["sky"]
            w.writerow([T["sources"][k]["id"], f"{X[k]:.4f}", f"{Y[k]:.4f}", f"{ra[k]:.9f}", f"{dec[k]:.9f}",
                        f"{f:.4f}", f"{zp - 2.5 * math.log10(f):.5f}", f"{snr:.1f}", f"{peak / f:.5f}", "OK"])
    err = np.array([[s["err_x"], s["err_y"]] for s in T["seeds"]])
    res = err - err.mean(0); rms = float(np.sqrt(np.mean(np.sum(res ** 2, 1))))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    import score_outputs
    seeds = list(csv.DictReader(open(visit / "reference_catalogs" / "gaia_seed.csv", newline="")))
    ax, ay = G.pixel_coords([float(r["ra_deg"]) for r in seeds], [float(r["dec_deg"]) for r in seeds], ctx)
    cat_rms = score_outputs.catalog_anchor_rms(np.column_stack([X, Y]), list(zip(ax, ay)))
    with open(out / "alignment_solution.csv", "w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["exposure_id", "dx_pix", "dy_pix", "rms_pix", "matched_sources"])
        for e in exps:
            w.writerow([e["id"], f"{e['dx']:.4f}", f"{e['dy']:.4f}", f"{rms:.4f}", len(T["seeds"])])
    cr = hot = 0
    import csv as _csv
    for row in _csv.DictReader(open(visit / "visit_asn.csv", newline="")):
        dq = np.loadtxt(visit / row["dq_file"], delimiter=",", dtype=np.int64)
        cr += int(np.count_nonzero(dq & 4096)); hot += int(np.count_nonzero(dq & 16))
    qc = {"visit_id": name, "filter": T["filter"], "num_sources": len(src),
          "background_median_e_s": round(float(np.median(mosaic)), 6), "cosmic_ray_pixels_masked": cr,
          "hot_pixels_masked": hot, "aperture_radius_pix": 3.0, "pixfrac": 0.8,
          "final_scale_arcsec_per_pix": ctx["pixel_scale_arcsec"], "astrometric_rms_pix": round(cat_rms, 4)}
    (out / "photometry_qc.json").write_text(json.dumps(qc, indent=2) + "\n")
    (out / "reduction_report.md").write_text(
        f"# ACS reduction report\n\nVisit {name} was calibrated with calacs-style bias, dark and flat correction and DQ masking, "
        f"registered to the Gaia-like anchors with AstroDrizzle-style alignment (x_mosaic = x_detector - dx_pix), coadded with "
        f"pixfrac 0.8, and measured with r = 3 px aperture photometry. Final source count: {len(src)}. Astrometric RMS: {cat_rms:.4f} pix. "
        f"Cosmic ray pixels masked: {cr}.\n")
    (out / "truth_summary.json").write_text(json.dumps(dict(visit=name, n_sources=len(src), registration_rms_pix=rms,
        catalog_anchor_rms_pix=cat_rms, closest_pair_pix=min_sep,
        own_aperture_over_total=float(np.median(own / np.array([s[2] for s in src]))), cr=cr, hot=hot), indent=1))
    print(name, "image lines", lines["full"], lines["partial"], "sources", len(src), "closest pair %.3f px" % min_sep, "rms %.4f catalog-anchor rms %.4f" % (rms, cat_rms), "cr", cr, "hot", hot, "bg %.6f" % qc["background_median_e_s"], "ap/total %.4f" % np.median(own / np.array([s[2] for s in src])))

if __name__ == "__main__":
    main(*sys.argv[1:4])
