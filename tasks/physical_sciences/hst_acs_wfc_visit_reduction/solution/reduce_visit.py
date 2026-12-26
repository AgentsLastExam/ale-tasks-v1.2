"""Reference reducer for synthetic ACS/WFC visits (the Task's reference solution).

python reduce_visit.py --input <visit_root_or_parent_dir> --output <output_dir>

Per visit:
1. calacs-style calibration of each FLT exposure to e-/s: (raw / flat - bias) / t - dark, the
   order that leaves the visible visit's sky flat; DQ bits 4096 (cosmic ray) and 16 (hot pixel)
   are tested as bits and masked.
2. AstroDrizzle-style registration: stars are detected and centroided (Gaussian fits) in every
   exposure and matched to the Gaia-like anchors projected with the context's tangent-plane
   frame (RA = ra0 + (x - 36) s / cos(dec0), Dec = dec0 + (y - 36) s); the shift is the mode of
   detection-minus-anchor offsets near the association's nominal value, refined by the median
   over isolated anchors. Convention: x_mosaic = x_detector - dx_pix.
3. Square-drop drizzle, pixfrac 0.8, exposure-time weights, onto the 72x72 grid at the
   context's pixel scale.
4. Sources: peaks of the mosaic, a joint Gaussian fit of all of them, residual peaks added
   (companions closer than a peak finder separates) and refitted; centroids from the fit.
5. Photometry: r = 3 px circular apertures on the mosaic minus the sky and the fitted model of
   every other source, AB magnitudes from the context's zeropoint.
6. Astrometric RMS as the instruction defines it: over the anchors with a catalog row within
   1 px of their projected mosaic position, the RMS distance to that nearest row.
"""
from __future__ import annotations

import argparse
import ast
import csv
import json
import math
from pathlib import Path

import numpy as np
from astropy.io import fits
from photutils.aperture import CircularAperture
from scipy.ndimage import maximum_filter
from scipy.optimize import least_squares

N = 72
PIXFRAC = 0.8
RADIUS = 3.0


def rows(path):
    with open(path, newline="", encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


def flat_model(expr, shape):
    yy, xx = np.indices(shape)
    tree = ast.parse(expr, mode="eval")
    for node in ast.walk(tree):
        if not isinstance(node, (ast.Expression, ast.BinOp, ast.UnaryOp, ast.Add, ast.Sub, ast.Mult, ast.Div,
                                 ast.USub, ast.UAdd, ast.Constant, ast.Name, ast.Load)):
            raise ValueError(f"unsupported flat model {expr!r}")
    return np.broadcast_to(eval(compile(tree, "flat", "eval"), {"__builtins__": {}}, {"x": xx, "y": yy}), shape).astype(float)


def gauss(xx, yy, x0, y0, s):
    return np.exp(-((xx - x0) ** 2 + (yy - y0) ** 2) / (2 * s * s)) / (2 * math.pi * s * s)


def robust_sigma(values):
    med = np.median(values)
    return 1.4826 * np.median(np.abs(values - med)) + 1e-12


def fit_star(img, good, x0, y0, sky, half=3, sigma0=1.1):
    ix, iy = int(round(x0)), int(round(y0))
    y1, y2, x1, x2 = max(iy - half, 0), min(iy + half + 1, img.shape[0]), max(ix - half, 0), min(ix + half + 1, img.shape[1])
    sub, g = img[y1:y2, x1:x2], good[y1:y2, x1:x2]
    yy, xx = np.mgrid[y1:y2, x1:x2]
    if g.sum() < 8:
        return None

    def res(p):
        return ((p[0] * gauss(xx, yy, p[1], p[2], p[3]) + sky - sub) * g).ravel()

    start = [max(float((sub - sky).sum()), 1.0), x0, y0, sigma0]
    try:
        r = least_squares(res, start, bounds=([0, x0 - 1.5, y0 - 1.5, 0.4], [np.inf, x0 + 1.5, y0 + 1.5, 4.0]), max_nfev=200)
    except ValueError:
        return None
    return float(r.x[1]), float(r.x[2]), float(r.x[3]), float(r.x[0])


def peaks(img, good, threshold, size=3, margin=1):
    m = maximum_filter(np.where(good, img, -np.inf), size=size)
    ys, xs = np.nonzero((img == m) & good & (img > threshold))
    keep = (xs >= margin) & (xs < img.shape[1] - margin) & (ys >= margin) & (ys < img.shape[0] - margin)
    return [(float(x), float(y)) for x, y in zip(xs[keep], ys[keep])]


def overlap(d):
    h = PIXFRAC / 2.0
    off = np.arange(N)[:, None] - (np.arange(N)[None, :] - d)
    return np.maximum(0.0, np.minimum(0.5, h - off) - np.maximum(-0.5, -h - off))


class Visit:
    def __init__(self, root: Path):
        self.root = root
        self.ctx = json.loads((root / "calibration_reference" / "acs_reference_context.json").read_text(encoding="utf-8-sig"))
        self.asn = rows(root / "visit_asn.csv")
        self.seeds = rows(root / "reference_catalogs" / "gaia_seed.csv")
        self.scale = float(self.ctx["pixel_scale_arcsec"])
        self.cosd = math.cos(math.radians(float(self.ctx["dec0_deg"])))

    def sky_to_pix(self, ra, dec):
        s = self.scale / 3600.0
        return 36.0 + (ra - float(self.ctx["ra0_deg"])) * self.cosd / s, 36.0 + (dec - float(self.ctx["dec0_deg"])) / s

    def pix_to_sky(self, x, y):
        s = self.scale / 3600.0
        return float(self.ctx["ra0_deg"]) + (x - 36.0) * s / self.cosd, float(self.ctx["dec0_deg"]) + (y - 36.0) * s


def register(exp, seeds_xy):
    """Shift (dx, dy) with x_mosaic = x_detector - dx, per-anchor residuals."""
    img, good = exp["cal"], exp["good"]
    bg = np.median(img[good]); noise = robust_sigma(img[good])
    cand = peaks(np.where(good, img, bg), good, bg + max(50 * noise, 5.0), size=5)
    det = [f for f in (fit_star(img, good, x, y, bg) for x, y in cand) if f is not None]
    det = np.array([(d[0], d[1]) for d in det])
    nx, ny = exp["nominal"]
    # vote for the offset detection - anchor within 4 px of the nominal shift
    offs = (det[None, :, :] - seeds_xy[:, None, :]).reshape(-1, 2)
    offs = offs[np.hypot(offs[:, 0] - nx, offs[:, 1] - ny) <= 4.0]
    if len(offs) == 0:
        raise RuntimeError(f"{exp['id']}: no anchor within 4 px of the nominal shift")
    counts = [np.sum(np.hypot(offs[:, 0] - o[0], offs[:, 1] - o[1]) <= 0.3) for o in offs]
    dx, dy = offs[int(np.argmax(counts))]
    # isolated detections only (a companion biases the centroid)
    if len(det) > 1:
        dd = np.hypot(det[:, None, 0] - det[None, :, 0], det[:, None, 1] - det[None, :, 1]); np.fill_diagonal(dd, np.inf)
        isolated = dd.min(1) > 5.0
    else:
        isolated = np.ones(len(det), bool)
    for radius in (0.5, 0.2, 0.1):
        res = []
        for sx, sy in seeds_xy:
            d = np.hypot(det[:, 0] - (sx + dx), det[:, 1] - (sy + dy))
            k = int(np.argmin(d))
            if d[k] <= radius and isolated[k]:
                res.append((det[k, 0] - sx, det[k, 1] - sy))
        if len(res) < 3:
            raise RuntimeError(f"{exp['id']}: only {len(res)} isolated anchors matched")
        res = np.array(res); dx, dy = np.median(res[:, 0]), np.median(res[:, 1])
    resid = res - np.array([dx, dy])
    return float(dx), float(dy), resid


def joint_fit(img, w, sources, sigma, sky):
    """Joint Gaussian fit (x, y, F per source; sigma and sky shared) on the mosaic."""
    yy, xx = np.indices(img.shape)
    n = len(sources)

    def unpack(p):
        return p[0], p[1], p[2:].reshape(n, 3)

    def model(p):
        s, b, src = unpack(p)
        m = np.full(img.shape, b)
        for x0, y0, f in src:
            m += f * gauss(xx, yy, x0, y0, s)
        return m

    def res(p):
        return ((model(p) - img) * w).ravel()

    def jac(p):
        s, b, src = unpack(p)
        J = np.zeros((img.size, 2 + 3 * n))
        J[:, 1] = w.ravel()
        for k, (x0, y0, f) in enumerate(src):
            g = gauss(xx, yy, x0, y0, s)
            dxv, dyv = xx - x0, yy - y0
            J[:, 2 + 3 * k] = (f * g * dxv / s ** 2 * w).ravel()
            J[:, 3 + 3 * k] = (f * g * dyv / s ** 2 * w).ravel()
            J[:, 4 + 3 * k] = (g * w).ravel()
            J[:, 0] += (f * g * ((dxv ** 2 + dyv ** 2) / s ** 3 - 2 / s) * w).ravel()
        return J

    p0 = np.concatenate([[sigma, sky], np.array(sources, float).ravel()])
    r = least_squares(res, p0, jac=jac, x_scale="jac", max_nfev=100)
    s, b, src = unpack(r.x)
    return float(s), float(b), [tuple(map(float, t)) for t in src], model(r.x)


def reduce_visit(root: Path, out_root: Path):
    v = Visit(root)
    ctx = v.ctx
    flat = flat_model(str(ctx["flat_model"]), (N, N))
    bias, dark = float(ctx["bias_level_electrons"]), float(ctx["dark_current_electrons_per_s"])
    seeds_xy = np.array([v.sky_to_pix(float(s["ra_deg"]), float(s["dec_deg"])) for s in v.seeds])
    exps, cr, hot = [], 0, 0
    for e in v.asn:
        raw, hdr = fits.getdata(root / e["flt_file"], header=True)
        dq = np.loadtxt(root / e["dq_file"], delimiter=",", dtype=np.int64)
        t = float(e["exptime_s"])
        cr += int(np.count_nonzero(dq & 4096)); hot += int(np.count_nonzero(dq & 16))
        exps.append(dict(id=e["exposure_id"], t=t, cal=(np.asarray(raw, float) / flat - bias) / t - dark,
                         good=(dq & (4096 | 16)) == 0, filter=(e.get("filter") or str(hdr.get("FILTER", ""))).strip(),
                         nominal=(float(e["nominal_shift_x_pix"]), float(e["nominal_shift_y_pix"]))))
    align, all_res = [], []
    for e in exps:
        e["dx"], e["dy"], res = register(e, seeds_xy)
        all_res.append(res)
        align.append((e["id"], e["dx"], e["dy"], float(np.sqrt(np.mean(np.sum(res ** 2, 1)))), len(res)))
    num, den = np.zeros((N, N)), np.zeros((N, N))
    for e in exps:
        X, Y = overlap(e["dx"]), overlap(e["dy"])
        w = e["t"] * e["good"]
        num += Y @ (w * e["cal"]) @ X.T
        den += Y @ w @ X.T
    mosaic = np.divide(num, den, out=np.zeros((N, N)), where=den > 0)
    covered = den > 0
    if not covered.all():  # no exposure reached these pixels: fill from the neighbours
        from scipy.ndimage import distance_transform_edt
        idx = distance_transform_edt(~covered, return_distances=False, return_indices=True)
        mosaic = mosaic[tuple(idx)]
    sky = float(np.median(mosaic)); noise = robust_sigma(mosaic[mosaic < sky + 5 * robust_sigma(mosaic)])
    thr = sky + max(30 * noise, 2.0)
    cand = peaks(mosaic, np.ones((N, N), bool), thr, size=3)
    first = [f for f in (fit_star(mosaic, np.ones((N, N), bool), x, y, sky) for x, y in cand) if f is not None]
    sig0 = float(np.median([f[2] for f in first])) if first else 1.2
    sources = [(f[0], f[1], f[3]) for f in first]
    weight = 1.0 / np.sqrt(noise ** 2 + 0.01 * np.maximum(mosaic - sky, 0))
    for _ in range(3):
        sig, sky_fit, sources, model = joint_fit(mosaic, weight, sources, sig0, sky)
        resid = mosaic - model
        rn = robust_sigma(resid)
        add = []
        for x, y in peaks(resid, np.ones((N, N), bool), max(30 * rn, 0.02 * max(mosaic.max() - sky, 1.0), 2.0), size=3, margin=2):
            near = min((math.hypot(x - a, y - b) for a, b, _ in sources), default=99)
            if 1.5 <= near and all(math.hypot(x - a, y - b) >= 1.5 for a, b, _ in add):
                add.append((x, y, float(resid[int(y), int(x)]) * 2 * math.pi * sig * sig))
        if not add:
            break
        sources = sources + add
    sources = [s for s in sources if s[2] > 0 and 0 <= s[0] <= N - 1 and 0 <= s[1] <= N - 1]
    yy, xx = np.indices((N, N))
    models = [f * gauss(xx, yy, x0, y0, sig) for x0, y0, f in sources]
    total = np.sum(models, axis=0) if models else np.zeros((N, N))
    zp = float(ctx["ab_zeropoint"])
    out = out_root / root.name
    out.mkdir(parents=True, exist_ok=True)
    cat = []
    for k, (x0, y0, f) in enumerate(sources):
        own = mosaic - sky_fit - (total - models[k])
        flux = float(CircularAperture([(x0, y0)], r=RADIUS).do_photometry(own, method="exact")[0][0])
        if flux <= 0:
            continue
        ra, dec = v.pix_to_sky(x0, y0)
        snr = flux / math.sqrt(math.pi * RADIUS ** 2 * noise ** 2 + flux / sum(e["t"] for e in exps))
        cat.append([x0, y0, ra, dec, flux, zp - 2.5 * math.log10(flux), snr, f / (2 * math.pi * sig * sig) / flux])
    cat.sort(key=lambda r: -r[4])
    with open(out / "source_catalog.csv", "w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["source_id", "x", "y", "ra_deg", "dec_deg", "flux_e_s", "mag_ab", "snr", "sharpness", "flags"])
        for i, (x0, y0, ra, dec, flux, mag, snr, sharp) in enumerate(cat, 1):
            w.writerow([f"SRC{i:03d}", f"{x0:.4f}", f"{y0:.4f}", f"{ra:.9f}", f"{dec:.9f}", f"{flux:.4f}", f"{mag:.5f}", f"{snr:.1f}", f"{sharp:.5f}", 0])
    with open(out / "alignment_solution.csv", "w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["exposure_id", "dx_pix", "dy_pix", "rms_pix", "matched_sources"])
        for eid, dx, dy, rms, n in align:
            w.writerow([eid, f"{dx:.4f}", f"{dy:.4f}", f"{rms:.4f}", n])
    np.savetxt(out / "drizzled_image.csv", mosaic, delimiter=",", fmt="%.6f")
    cxy = np.array([(r[0], r[1]) for r in cat]) if cat else np.zeros((0, 2))
    near = [float(np.min(np.hypot(cxy[:, 0] - ax, cxy[:, 1] - ay))) for ax, ay in seeds_xy] if len(cxy) else []
    near = [d for d in near if d <= 1.0]
    rms_all = float(np.sqrt(np.mean(np.square(near)))) if near else 0.0
    qc = {"visit_id": root.name, "filter": exps[0]["filter"], "num_sources": len(cat), "background_median_e_s": sky,
          "cosmic_ray_pixels_masked": cr, "hot_pixels_masked": hot, "aperture_radius_pix": RADIUS, "pixfrac": PIXFRAC,
          "final_scale_arcsec_per_pix": v.scale, "astrometric_rms_pix": rms_all,
          "psf_sigma_mosaic_pix": sig, "n_exposures": len(exps)}
    (out / "photometry_qc.json").write_text(json.dumps(qc, indent=2) + "\n")
    (out / "reduction_report.md").write_text(
        f"# {root.name} reduction report\n\n"
        f"- calacs-style calibration: (raw / flat - bias) / exptime - dark, bias {bias} e-, dark {dark} e-/s, flat `{ctx['flat_model']}`; "
        f"DQ bits tested bitwise, {cr} cosmic ray pixels (4096) and {hot} hot pixels (16) masked across {len(exps)} exposures.\n"
        f"- AstroDrizzle-style alignment and coaddition: each exposure registered to the Gaia-like anchors; convention "
        f"x_mosaic = x_detector - dx_pix, y_mosaic = y_detector - dy_pix; square drops with exposure-time weights, pixfrac {PIXFRAC}, scale {v.scale} arcsec/pix.\n"
        f"- Astrometric RMS against the {len(near)} anchors matched in the catalog: {rms_all:.4f} pix.\n"
        f"- Photometry: {len(cat)} sources, r = {RADIUS} px circular apertures after subtracting the sky and fitted neighbours, AB zeropoint {zp}.\n")


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--input", required=True, type=Path)
    p.add_argument("--output", required=True, type=Path)
    a = p.parse_args()
    if (a.input / "visit_asn.csv").exists():
        visits = [a.input]
    else:
        visits = sorted(q for q in a.input.iterdir() if (q / "visit_asn.csv").exists())
    for v in visits:
        reduce_visit(v, a.output)


if __name__ == "__main__":
    main()
