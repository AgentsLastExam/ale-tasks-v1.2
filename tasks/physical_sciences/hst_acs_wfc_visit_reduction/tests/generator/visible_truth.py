"""Truth of the v1.1 visible visit, from the joint fit (fits/visible_truth.json): the anchors match
the fitted positions to 1e-4 px, so the fit stands in for the generator's truth."""
import csv, json, math
from pathlib import Path
import numpy as np
from astropy.io import fits
import genlib as G
REL = Path.home()/"ale/v11-rebuild/data/physical_sciences__hst_acs_wfc_visit_reduction/base"
v = REL/"input/acs_visit_f606w_lockman"
ctx = json.loads((v/"calibration_reference/acs_reference_context.json").read_text())
F = json.load(open("fits/visible_truth.json"))
src = sorted(F["sources"], key=lambda s: -s["flux"])
X = np.array([s["x"] for s in src]); Y = np.array([s["y"] for s in src])
exps = []
for j, e in enumerate(csv.DictReader(open(v/"visit_asn.csv", newline=""))):
    h = fits.getheader(v/e["flt_file"])
    exps.append(dict(id=e["exposure_id"], t=float(e["exptime_s"]), dx=float(h["SHIFTX"]), dy=float(h["SHIFTY"]), sigma=F["sigmas"][j],
                     nominal=[float(e["nominal_shift_x_pix"]), float(e["nominal_shift_y_pix"])]))
seeds = []
for s in csv.DictReader(open(v/"reference_catalogs/gaia_seed.csv", newline="")):
    sx, sy = G.pixel_coords(float(s["ra_deg"]), float(s["dec_deg"]), ctx)
    k = int(np.argmin(np.hypot(X-sx, Y-sy)))
    seeds.append(dict(id=s["source_id"], err_x=float(sx-X[k]), err_y=float(sy-Y[k]), g_mag=float(s["g_mag"]), truth_index=k))
T = dict(visit="acs_visit_f606w_lockman", filter="F606W", context=ctx, sky=F["sky"], read_noise=5.6,
         sources=[dict(id=f"S{k+1:03d}", x=s["x"], y=s["y"], flux_total=s["flux"]) for k, s in enumerate(src)],
         exposures=exps, seeds=seeds, note="fitted to v1.1's visible exposures (data minus model 7.5-19.7 e- rms against 5.6 e- read noise); anchors agree to 1e-4 px")
Path("truth").mkdir(exist_ok=True)
Path("truth/acs_visit_f606w_lockman.json").write_text(json.dumps(T, indent=1))
print("visible truth: sources", len(src), "max seed err %.5f px" % max(math.hypot(s["err_x"], s["err_y"]) for s in seeds))
