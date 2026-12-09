"""Generate the hidden ACS/WFC visits of the rebuilt Task (build-time only; never in the solver image).

usage: gen_visits.py <out_dir> [cr_scale]
Writes <out_dir>/visits/<visit>/ (the agent-facing schema of v1.1) and <out_dir>/truth/<visit>.json.

Forward model (genlib.py docstring), inferred from v1.1's visible visit, with what v1.1's hidden
visits did not vary now varied per visit: exposure count and times, true dithers that depart
from the association's nominal values by up to 0.4 px and span +-2.3 px, bias, dark, flat
coefficients, AB zeropoint (the filter's ACS/WFC value), PSF width, sky, read noise, sky position
(one field at Dec +52.8, where 1/cos(dec) matters), companion pairs 2.6-4.0 px apart and one
2.0 px pair per visit with a companion of 0.45 / 0.40 the primary's flux (the visible visit's
closest pair: 1.908 px, 0.49), cosmic-ray tracks of 1-8 pixels and 4,000-80,000 e- per pixel
that bias an unmasked mosaic, and hot pixels that really are hot (0.5-6 e-/s of extra dark
current, fixed on the detector, flagged in every exposure; one cosmic ray per visit lands on a
hot pixel, so one pixel carries both bits; three per visit sit on or beside the cores of the
faintest isolated stars at 25-60 e-/s, so an unmasked reduction biases those stars).
The 2.0 px pair and the hot pixels on cores take no random draws: the other sources, anchors,
cosmic rays and noise are those of the visits without them.
Gaia-like anchors: the brightest stars, positions with 0.015 px per-axis error, G = AB + a
filter offset + 0.08 mag scatter (v1.1: exact positions, G = AB + 0.12).
"""
from __future__ import annotations
import csv, json, math, sys
from pathlib import Path
import numpy as np
from astropy.io import fits
import genlib as G

N = G.N
SPECS = [
    dict(name="acs_visit_f475w_egs", filter="F475W", zp=26.068, bias=96.8, dark=0.0128,
         flat="1 - 0.00048*(x-36) + 0.00062*(y-36)", ra0=214.8262, dec0=52.8187, sky=0.004, rn=5.1,
         exposures=[(412, 0.734, -0.418, 0.500, -0.250), (437, -1.212, 1.045, -1.000, 1.000),
                    (465, 1.875, 0.582, 1.500, 0.500)],
         sigma0=0.96, dsigma=0.02, singles=22, pairs=[2.6, 2.9, 3.2, 3.6, 4.0], seeds=10, g_offset=-0.31,
         n_cr=55, n_hot=16, rng=4751, close_pair=(2.0, 0.45),
         core_hot=[(1, (0, 0), 25.0), (2, (1, 0), 40.0), (3, (0, 1), 60.0)]),
    dict(name="acs_visit_f814w_cosmos", filter="F814W", zp=25.937, bias=110.5, dark=0.0236,
         flat="1 + 0.00071*(x-36) + 0.00029*(y-36)", ra0=150.1189, dec0=2.2547, sky=0.007, rn=6.3,
         exposures=[(355, -2.144, 0.873, -2.000, 1.000), (382, 0.612, -1.956, 0.500, -2.000),
                    (401, 2.318, 1.407, 2.000, 1.500), (368, -0.527, 2.205, -0.500, 2.000),
                    (420, 1.096, -0.664, 1.000, -0.500)],
         sigma0=1.12, dsigma=0.03, singles=25, pairs=[2.8, 3.1, 3.5, 3.9], seeds=14, g_offset=0.43,
         n_cr=45, n_hot=14, rng=8143, close_pair=(2.0, 0.40),
         core_hot=[(1, (0, 0), 25.0), (3, (1, 0), 40.0), (5, (0, 1), 60.0)]),
]
README = """# {name}

Synthetic ACS/WFC {filt} association with {n} dithered FLT-like inputs.
The files are original benchmark artifacts, not observed HST data. They
preserve the calibration structure needed for a deterministic HST
reduction task: bias/dark/flat correction, DQ masking, exposure
registration, drizzle-like coaddition, source extraction, and calibrated
aperture photometry.
"""


def write_flt(path, data, cards):
    """A single-HDU FITS file laid out as v1.1's FLT files are: mandatory keywords, then the cards,
    values right-justified in columns 11-30 without comments, float64 big-endian data."""
    def card(key, value):
        if isinstance(value, bool):
            text = "T" if value else "F"
        elif isinstance(value, str):
            text = f"'{value}'"
        else:
            text = repr(value)
        return f"{key:<8}= {text:>20}".ljust(80)
    head = [card("SIMPLE", True), card("BITPIX", -64), card("NAXIS", 2), card("NAXIS1", data.shape[1]), card("NAXIS2", data.shape[0])]
    head += [card(k, v) for k, v in cards] + ["END".ljust(80)]
    block = "".join(head).encode("ascii")
    block += b" " * (-len(block) % 2880)
    payload = np.ascontiguousarray(data, dtype=">f8").tobytes()
    payload += b"\0" * (-len(payload) % 2880)
    Path(path).write_bytes(block + payload)


def place_sources(spec, rng):
    pts, flux = [], []
    def ok(x, y, sep=6.0):
        return 8.0 <= x <= 64.0 and 8.0 <= y <= 64.0 and all(math.hypot(x - a, y - b) >= sep for a, b in pts)
    for d in spec["pairs"]:
        while True:
            x, y = rng.uniform(10, 62, 2); th = rng.uniform(0, 2 * math.pi)
            x2, y2 = x + d * math.cos(th), y + d * math.sin(th)
            if ok(x, y) and ok(x2, y2) and math.hypot(x - x2, y - y2) > 0:
                f1 = math.exp(rng.uniform(math.log(2000), math.log(15000))); f2 = f1 * rng.uniform(0.3, 1.0)
                pts += [(x, y), (x2, y2)]; flux += [f1, f2]; break
    while len(pts) < 2 * len(spec["pairs"]) + spec["singles"]:
        x, y = rng.uniform(8, 64, 2)
        if ok(x, y):
            pts.append((x, y)); flux.append(math.exp(rng.uniform(math.log(750), math.log(16000))))
    order = np.argsort(-np.array(flux))
    return [(pts[k][0], pts[k][1], flux[k]) for k in order], [int(np.where(order == i)[0][0]) for i in range(len(order))]


def nearest_other(xy, k, x, y):
    others = np.delete(xy, k, axis=0)
    return float(np.hypot(others[:, 0] - x, others[:, 1] - y).min())


def add_close_pair(spec, sources):
    """spec["close_pair"] = (separation px, flux ratio): a companion beside the brightest star that
    is not an anchor and has no other star within 8 px, on the side with the most room (10 deg
    steps, inside 8-64 px and at least 6 px from every other star). Takes no random draws."""
    sep, ratio = spec["close_pair"]
    xy = np.array([(x, y) for x, y, _ in sources])
    for k in range(spec["seeds"], len(sources)):
        X, Y, F = sources[k]
        if nearest_other(xy, k, X, Y) < 8.0:
            continue
        best = None
        for deg in range(0, 360, 10):
            cx, cy = X + sep * math.cos(math.radians(deg)), Y + sep * math.sin(math.radians(deg))
            room = nearest_other(xy, k, cx, cy)
            if 8.0 <= cx <= 64.0 and 8.0 <= cy <= 64.0 and room >= 6.0 and (best is None or room > best[0]):
                best = (room, cx, cy)
        if best is None:
            continue
        companion = (best[1], best[2], F * ratio)
        out = sorted(sources + [companion], key=lambda s: -s[2])
        assert out[:spec["seeds"]] == sources[:spec["seeds"]], "the companion must not change the anchors"
        return out, dict(primary=out.index(sources[k]), companion=out.index(companion), separation=sep, flux_ratio=ratio)
    raise SystemExit(f"{spec['name']}: no star has room for the close pair")


def core_hot_pixels(spec, sources, hot, hot_rate):
    """Move the last len(spec["core_hot"]) hot pixels onto or beside the cores of the faintest stars
    with no other star within 6 px: per entry (exposure j, (ox, oy), rate), the detector pixel
    nearest that star's position in exposure j, plus (ox, oy). hot[0] (the one a cosmic ray also
    hits) and the hot-pixel count stay; takes no random draws."""
    xy = np.array([(x, y) for x, y, _ in sources])
    faint = [k for k in range(len(sources) - 1, -1, -1) if nearest_other(xy, k, *xy[k]) >= 6.0]
    placed = []
    for slot, ((j, (ox, oy), rate), k) in zip(range(len(hot) - len(spec["core_hot"]), len(hot)), zip(spec["core_hot"], faint)):
        _, dx, dy, _, _ = spec["exposures"][j - 1]
        X, Y, _ = sources[k]
        p = (int(round(Y + dy)) + oy, int(round(X + dx)) + ox)
        assert p not in hot and slot > 0
        del hot_rate[hot[slot]]
        hot[slot] = p; hot_rate[p] = rate
        placed.append(dict(y=p[0], x=p[1], rate=rate, star=k, exposure=j,
                           offset_from_core_pix=[round(p[1] - (X + dx), 3), round(p[0] - (Y + dy), 3)]))
    assert len(placed) == len(spec["core_hot"])
    return placed


def cr_tracks(rng, n_events, t):
    """Pixels hit and the charge (e-) per pixel for one exposure."""
    hits = {}
    for _ in range(n_events):
        length = rng.choice([1, 1, 1, 2, 2, 3, 3, 4, 5, 6, 8])
        x, y = rng.integers(0, N, 2); dx, dy = rng.choice([-1, 0, 1], 2)
        if dx == 0 and dy == 0:
            dx = 1
        for _ in range(length):
            if 0 <= x < N and 0 <= y < N:
                hits[(int(y), int(x))] = hits.get((int(y), int(x)), 0.0) + math.exp(rng.uniform(math.log(4000), math.log(80000)))
            if rng.random() < 0.3:
                dx, dy = rng.choice([-1, 0, 1], 2) if rng.random() < 0.5 else (dx, dy)
                if dx == 0 and dy == 0:
                    dx = 1
            x += dx; y += dy
    return hits


def generate(spec, out: Path, cr_scale=1.0):
    rng = np.random.default_rng(spec["rng"])
    vdir = out / "visits" / spec["name"]
    for sub in ("exposures", "dq", "calibration_reference", "reference_catalogs"):
        (vdir / sub).mkdir(parents=True, exist_ok=True)
    sources, _ = place_sources(spec, rng)
    sources, close_pair = add_close_pair(spec, sources)
    ctx = {"bias_level_electrons": spec["bias"], "dark_current_electrons_per_s": spec["dark"],
           "flat_model": spec["flat"], "dq_flags": {"16": "hot pixel", "4096": "cosmic ray"},
           "ab_zeropoint": spec["zp"], "pixel_scale_arcsec": 0.05, "ra0_deg": spec["ra0"], "dec0_deg": spec["dec0"]}
    (vdir / "calibration_reference/acs_reference_context.json").write_text(json.dumps(ctx, indent=2) + "\n")
    (vdir / "README_VISIT.md").write_text(README.format(name=spec["name"], filt=spec["filter"], n=len(spec["exposures"])))
    yy, xx = np.indices((N, N)); flat = G.flat_eval(spec["flat"], xx, yy)
    hot = set()
    while len(hot) < spec["n_hot"]:
        hot.add((int(rng.integers(1, N - 1)), int(rng.integers(1, N - 1))))
    hot = sorted(hot); hot_rate = {p: math.exp(rng.uniform(math.log(0.5), math.log(6.0))) for p in hot}
    core_hot = core_hot_pixels(spec, sources, hot, hot_rate)
    asn_rows, exp_truth = [], []
    for j, (t, dx, dy, nx, ny) in enumerate(spec["exposures"], 1):
        eid = f"{spec['name']}_j{j:02d}"; sigma = spec["sigma0"] + spec["dsigma"] * (j - 1)
        hits = cr_tracks(rng, int(round(spec["n_cr"] * cr_scale)), t)
        if j == 1:  # one cosmic ray on a hot pixel: that pixel carries both flags
            hits[hot[0]] = hits.get(hot[0], 0.0) + 20000.0
        dq = np.zeros((N, N), int)
        for (py, px) in hits: dq[py, px] |= 4096
        for p in hot: dq[p] |= 16
        rate = G.rate_image(sources, sigma, dx, dy, spec["sky"])
        hotmap = np.zeros((N, N))
        for p, r in hot_rate.items(): hotmap[p] = r
        raw = flat * (spec["bias"] + t * (spec["dark"] + hotmap + rate))
        for (py, px), q in hits.items(): raw[py, px] += q
        raw += rng.normal(0.0, spec["rn"], (N, N))
        write_flt(vdir / "exposures" / f"{eid}_flt.fits", raw,
                  [("EXPTIME", int(t)), ("FILTER", spec["filter"]), ("RA0", spec["ra0"]), ("DEC0", spec["dec0"]), ("CCDGAIN", 2)])
        with open(vdir / "dq" / f"{eid}_dq.csv", "w", newline="") as fh:
            for row in dq: fh.write(",".join(str(int(v)) for v in row) + "\n")
        asn_rows.append([eid, f"exposures/{eid}_flt.fits", f"dq/{eid}_dq.csv", f"{float(t):.1f}", f"{nx:.3f}", f"{ny:.3f}", spec["filter"]])
        exp_truth.append(dict(id=eid, t=t, dx=dx, dy=dy, sigma=sigma, nominal=[nx, ny], cr=int(np.count_nonzero(dq & 4096)),
                              hot=int(np.count_nonzero(dq & 16)), both=int(np.count_nonzero((dq & 4112) == 4112)),
                              good=(dq & 4112) == 0))
    with open(vdir / "visit_asn.csv", "w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n")
        w.writerow(["exposure_id", "flt_file", "dq_file", "exptime_s", "nominal_shift_x_pix", "nominal_shift_y_pix", "filter"])
        w.writerows(asn_rows)
    # coverage after masking
    _, den = G.drizzle([np.zeros((N, N))] * len(exp_truth), [e["t"] * e["good"] for e in exp_truth], [(e["dx"], e["dy"]) for e in exp_truth])
    if den.min() <= 0:
        raise SystemExit(f"{spec['name']}: {int((den <= 0).sum())} output pixels lose all weight after masking; change rng")
    # Gaia-like anchors: the brightest stars
    seeds = []
    for k in range(spec["seeds"]):
        X, Y, F = sources[k]
        ex, ey = rng.normal(0, 0.015, 2)
        ra, dec = G.sky_coords(X + ex, Y + ey, ctx)
        g = spec["zp"] - 2.5 * math.log10(F) + spec["g_offset"] + rng.normal(0, 0.08)
        seeds.append((f"S{k + 1:03d}", float(ra), float(dec), g, float(ex), float(ey)))
    with open(vdir / "reference_catalogs/gaia_seed.csv", "w", newline="") as fh:
        w = csv.writer(fh, lineterminator="\n"); w.writerow(["source_id", "ra_deg", "dec_deg", "g_mag"])
        for s in sorted(seeds, key=lambda s: s[3]): w.writerow([s[0], f"{s[1]:.9f}", f"{s[2]:.9f}", f"{s[3]:.4f}"])
    truth = dict(visit=spec["name"], filter=spec["filter"], context=ctx, sky=spec["sky"], read_noise=spec["rn"],
                 sources=[dict(id=f"S{k + 1:03d}", x=X, y=Y, flux_total=F) for k, (X, Y, F) in enumerate(sources)],
                 exposures=[{k: v for k, v in e.items() if k != "good"} for e in exp_truth],
                 seeds=[dict(id=s[0], err_x=s[4], err_y=s[5], g_mag=s[3]) for s in seeds],
                 hot_pixels=[dict(y=p[0], x=p[1], rate=hot_rate[p]) for p in hot], pairs=spec["pairs"] + [close_pair["separation"]],
                 close_pair=dict(close_pair, primary=f"S{close_pair['primary'] + 1:03d}", companion=f"S{close_pair['companion'] + 1:03d}"),
                 hot_on_cores=[dict(h, star=f"S{h['star'] + 1:03d}") for h in core_hot])
    (out / "truth").mkdir(parents=True, exist_ok=True)
    (out / "truth" / f"{spec['name']}.json").write_text(json.dumps(truth, indent=1))
    print(spec["name"], "sources", len(sources), "exposures", len(exp_truth), "CR px", [e["cr"] for e in exp_truth],
          "hot", [e["hot"] for e in exp_truth], "both", sum(e["both"] for e in exp_truth), "min weight %.1f" % den.min(),
          "close pair", truth["close_pair"], "hot on cores", truth["hot_on_cores"])


if __name__ == "__main__":
    out = Path(sys.argv[1]); scale = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0
    for spec in SPECS:
        generate(spec, out, scale)
