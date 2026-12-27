"""Joint fit of the visible visit with per-exposure Gaussian sigma (point-sampled), init from R06's
catalog; compares calibration orders and noise models. Writes fits/visible_truth.json."""
import csv, json, math, sys
from pathlib import Path
import numpy as np
from astropy.io import fits
from scipy.optimize import least_squares
from scipy.sparse import lil_matrix
REL = Path.home()/"ale/v11-rebuild/data/physical_sciences__hst_acs_wfc_visit_reduction/base"
N = 72
def rows(p):
    with open(p, newline="") as f: return list(csv.DictReader(f))
v = REL/"input/acs_visit_f606w_lockman"
ctx = json.loads((v/"calibration_reference/acs_reference_context.json").read_text())
yy, xx = np.indices((N, N)); flat = 1+.00055*(xx-36)-.00035*(yy-36)
ex = []
for e in rows(v/"visit_asn.csv"):
    raw, h = fits.getdata(v/e["flt_file"], header=True)
    dq = np.loadtxt(v/e["dq_file"], delimiter=",", dtype=int)
    ex.append(dict(raw=raw.astype(float), good=dq == 0, t=float(e["exptime_s"]), dx=float(h["SHIFTX"]), dy=float(h["SHIFTY"])))
cat = rows(Path("r06vis/out/acs_visit_f606w_lockman/source_catalog.csv"))
init = np.array([[float(r["x"]), float(r["y"]), float(r["flux_e_s"])/0.96] for r in cat])
n = len(init); B, D = ctx["bias_level_electrons"], ctx["dark_current_electrons_per_s"]
# params: sigma_j (4), sky, read noise not fitted; sources (x, y, F)
def rate(p, j):
    s = p[j]; sky = p[4]; src = p[5:].reshape(n, 3)
    m = np.full((N, N), sky)
    for X, Y, F in src:
        m += F*np.exp(-((xx-X-ex[j]["dx"])**2+(yy-Y-ex[j]["dy"])**2)/(2*s*s))/(2*math.pi*s*s)
    return m
def raw_model(p, j, order):
    e = ex[j]
    if order == "flatfirst":
        return flat*(B + e["t"]*(D + rate(p, j)))
    return B + D*e["t"] + flat*e["t"]*rate(p, j)
def resid(p, order, rn):
    out = []
    for j, e in enumerate(ex):
        m = raw_model(p, j, order)
        sig = np.sqrt(rn**2 + np.maximum(m - B - D*e["t"], 0))
        out.append(((e["raw"]-m)/sig)[e["good"]])
    return np.concatenate(out)
results = {}
for order in ("calacs", "flatfirst"):
    p0 = np.concatenate([[1.045, 1.07, 1.095, 1.12, 0.0005], init.ravel()])
    r = least_squares(resid, p0, args=(order, 5.6), x_scale="jac", max_nfev=60, method="trf")
    chi = np.sum(r.fun**2)/(len(r.fun)-len(p0))
    print(order, "redchi2 %.4f sigmas %s sky %.6f nfev %d" % (chi, np.round(r.x[:4], 5), r.x[4], r.nfev), flush=True)
    results[order] = r
best = min(results, key=lambda k: np.sum(results[k].fun**2))
r = results[best]; p = r.x
# noise check: residual variance vs model signal, in raw e-
allres, allsig = [], []
for j, e in enumerate(ex):
    m = raw_model(p, j, best); d = (e["raw"]-m)[e["good"]]; s = np.maximum(m-B-D*e["t"], 0)[e["good"]]
    allres.append(d); allsig.append(s)
d = np.concatenate(allres); s = np.concatenate(allsig)
for lo, hi in ((0, 10), (10, 100), (100, 1000), (1000, 10000), (10000, 1e7)):
    k = (s >= lo) & (s < hi)
    if k.sum() > 20:
        print(" signal %6g-%6g e-: n=%5d resid var %.2f  (rn^2+signal = %.2f)" % (lo, hi, k.sum(), d[k].var(), 5.6**2+s[k].mean()))
src = p[5:].reshape(n, 3)
json.dump(dict(order=best, sigmas=p[:4].tolist(), sky=p[4], sources=[dict(x=a, y=b, flux=c) for a, b, c in src.tolist()]), open("fits/visible_truth.json", "w"), indent=1)
