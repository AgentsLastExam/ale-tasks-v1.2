"""Independent drop-cutter toolpath for a flat end mill over the public target (Machining197 + Machining548).

Heightmap of the target's upper envelope -> grey dilation by the cutter disk (and the exposed shank
above the cutting length) -> conservative staircase rasters in X and Y.  Every horizontal segment sits at
or above the requirement of both of its end samples, and the dilation radius carries a margin larger
than half the sample spacing, so no intermediate position can touch the target.  All motions are feeds
except the first approach far above the stock.  Writes G-code lines for a FreeCAD Custom operation.
Usage: gen_dropcutter.py out.ngc [--radius 1.5 --cut 6.16 --shank-radius 1.7 --step 1.0 --grid 0.1]
       [--meshes DIR with Model-Machining197.stl and Model-Machining548.stl]
"""
import argparse, json, math
from pathlib import Path
import numpy as np
import trimesh
from scipy import ndimage

p = argparse.ArgumentParser()
p.add_argument("out"); p.add_argument("--radius", type=float, default=1.5)
p.add_argument("--cut", type=float, default=6.16); p.add_argument("--shank-radius", type=float, default=1.7)
p.add_argument("--step", type=float, default=1.0); p.add_argument("--grid", type=float, default=0.1)
p.add_argument("--allow", type=float, default=0.03); p.add_argument("--margin", type=float, default=0.12)
p.add_argument("--feed", type=float, default=1200.0); p.add_argument("--dirs", default="xy")
p.add_argument("--ball", action="store_true"); p.add_argument("--rest-flat-radius", type=float, default=0.0)
p.add_argument("--meshes", default="/meshes")
a = p.parse_args()
stock = np.array([-54.27506381372981, -54.37010000000001, -11.9940002457524, 54.27506381372981, 54.37010000000001, 0.15])
top = stock[5]
g = a.grid
xs = np.arange(stock[0], stock[3] + 1e-9, g); ys = np.arange(stock[1], stock[4] + 1e-9, g)
H = np.full((len(xs), len(ys)), -np.inf)
rng = np.random.default_rng(0)
for name in ("Model-Machining197", "Model-Machining548"):
    tri = trimesh.load_mesh(f"{a.meshes}/{name}.stl", process=False).triangles
    for s in range(0, len(tri), 20000):
        t = tri[s:s + 20000]
        area = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) / 2
        # points: vertices, edge points and interior samples at ~g/3 spacing
        # large triangles (planar faces) are rasterized exactly at grid points below; sampling would leave holes
        large = area > 0.5
        for tt in t[large]:
            lo = np.floor((tt[:, :2].min(0) - [stock[0], stock[1]]) / g).astype(int) - 1
            hi = np.ceil((tt[:, :2].max(0) - [stock[0], stock[1]]) / g).astype(int) + 1
            lo = np.maximum(lo, 0); hi = np.minimum(hi, [len(xs) - 1, len(ys) - 1])
            if np.any(hi < lo):
                continue
            gx, gy = np.meshgrid(np.arange(lo[0], hi[0] + 1), np.arange(lo[1], hi[1] + 1), indexing="ij")
            P = np.stack([xs[gx].ravel(), ys[gy].ravel()], 1)
            u = tt[1, :2] - tt[0, :2]; w = tt[2, :2] - tt[0, :2]; den = u[0] * w[1] - u[1] * w[0]
            if abs(den) < 1e-12:
                continue
            v = P - tt[0, :2]
            aa = (v[:, 0] * w[1] - w[0] * v[:, 1]) / den; bb = (u[0] * v[:, 1] - v[:, 0] * u[1]) / den
            m = (aa >= -1e-6) & (bb >= -1e-6) & (aa + bb <= 1 + 1e-6)
            if m.any():
                z = tt[0, 2] + aa[m] * (tt[1, 2] - tt[0, 2]) + bb[m] * (tt[2, 2] - tt[0, 2])
                np.maximum.at(H, (gx.ravel()[m], gy.ravel()[m]), z)
        n = np.clip((area / (g / 3) ** 2).astype(int) + 1, 1, 4000)
        idx = np.repeat(np.arange(len(t)), n)
        w = rng.random((len(idx), 2)); f = w.sum(1) > 1; w[f] = 1 - w[f]
        pts = t[idx, 0] + w[:, :1] * (t[idx, 1] - t[idx, 0]) + w[:, 1:] * (t[idx, 2] - t[idx, 0])
        edge = []
        for i, j in ((0, 1), (1, 2), (2, 0)):
            L = np.linalg.norm(t[:, j] - t[:, i], axis=1)
            m = np.clip((L / (g / 3)).astype(int) + 1, 1, 2000)
            k = np.repeat(np.arange(len(t)), m); u = (np.concatenate([np.arange(c) for c in m]) / np.repeat(m, m))[:, None]
            edge.append(t[k, i] + u * (t[k, j] - t[k, i]))
        pts = np.vstack([pts, t.reshape(-1, 3), *edge])
        ix = np.rint((pts[:, 0] - stock[0]) / g).astype(int); iy = np.rint((pts[:, 1] - stock[1]) / g).astype(int)
        ok = (ix >= 0) & (ix < len(xs)) & (iy >= 0) & (iy < len(ys))
        np.maximum.at(H, (ix[ok], iy[ok]), pts[ok, 2])
# cells with no target surface: leave at stock top (never machined)
H[~np.isfinite(H)] = top
# rounding each sample to its nearest cell moves it by up to g/sqrt(2); the margin covers that and the sample spacing
def disk(radius):
    k = int(math.ceil(radius / g)); u = np.arange(-k, k + 1) * g
    return (u[:, None] ** 2 + u[None, :] ** 2) <= radius ** 2
if a.ball:
    # tip height >= h + sqrt(r^2 - d^2) - r; distances shortened by the margin (conservative)
    k = int(math.ceil((a.radius + a.margin) / g)); u = np.arange(-k, k + 1) * g
    d = np.sqrt(u[:, None] ** 2 + u[None, :] ** 2)
    fp = d <= a.radius + a.margin
    dd = np.clip(d - a.margin, 0, a.radius)
    st = np.where(fp, np.sqrt(np.maximum(a.radius ** 2 - dd ** 2, 0)) - a.radius, 0.0)
    T = ndimage.grey_dilation(H, footprint=fp, structure=st)
else:
    T = ndimage.grey_dilation(H, footprint=disk(a.radius + a.margin))
T = np.maximum(T, ndimage.grey_dilation(H, footprint=disk(a.shank_radius + a.margin)) - a.cut)
T = T + a.allow
floor = top - a.cut + 0.03          # keep the shank out of the stock
T = np.maximum(T, floor)
T = np.minimum(T, top + 2.0)        # nothing to cut above the stock
keep = np.ones_like(T, dtype=bool)
if a.rest_flat_radius:
    # material left by an earlier flat pass of this radius (same allowance, cut length 6.16)
    Tf = np.maximum(ndimage.grey_dilation(H, footprint=disk(a.rest_flat_radius + a.margin)), ndimage.grey_dilation(H, footprint=disk(1.7 + a.margin)) - 6.16) + a.allow
    Tf = np.minimum(np.maximum(Tf, top - 6.16 + 0.03), top + 2.0)
    R = ndimage.grey_erosion(Tf, footprint=disk(a.rest_flat_radius))
    k = int(math.ceil(a.radius / g)); u = np.arange(-k, k + 1) * g
    d = np.sqrt(u[:, None] ** 2 + u[None, :] ** 2); fp2 = d <= a.radius
    st2 = np.where(fp2, np.sqrt(np.maximum(a.radius ** 2 - d ** 2, 0)) - a.radius, 0.0)
    touch = ndimage.grey_dilation(R, footprint=fp2, structure=st2)
    keep = T < touch - 0.02
    keep = ndimage.binary_dilation(keep, iterations=3)
lines = ["G0 Z12", f"G0 X{xs[0]:.4f} Y{ys[0]:.4f}", f"G1 Z{top + 2:.4f} F{a.feed:.0f}"]
moves = 0
def raster(axis):
    global moves
    n_lines = int(math.floor((stock[4 if axis == 'x' else 3] - stock[1 if axis == 'x' else 0]) / a.step)) + 1
    for k in range(n_lines):
        if axis == "x":
            j = min(int(round(k * a.step / g)), len(ys) - 1); prof = T[:, j]; kp = keep[:, j]; coord = xs; fixed = ys[j]
        else:
            i = min(int(round(k * a.step / g)), len(xs) - 1); prof = T[i, :]; kp = keep[i, :]; coord = ys; fixed = xs[i]
        if k % 2: prof = prof[::-1]; coord = coord[::-1]; kp = kp[::-1]
        def xy(c):
            return f"X{c:.4f} Y{fixed:.4f}" if axis == "x" else f"X{fixed:.4f} Y{c:.4f}"
        idx = np.flatnonzero(kp)
        if not len(idx):
            continue
        spans = np.split(idx, np.flatnonzero(np.diff(idx) > 1) + 1)
        for span in spans:
            a0, a1 = span[0], min(span[-1] + 1, len(prof) - 1)
            if a1 <= a0:
                continue
            seg = np.maximum(prof[a0:a1], prof[a0 + 1:a1 + 1])
            lines.append(f"G1 Z{top + 2:.4f}"); lines.append("G1 " + xy(coord[a0])); moves += 2
            z = seg[0]; lines.append(f"G1 Z{z:.4f}"); moves += 1
            for s_ in range(1, len(seg)):
                if abs(seg[s_] - z) > 1e-6:
                    lines.append("G1 " + xy(coord[a0 + s_])); lines.append(f"G1 Z{seg[s_]:.4f}")
                    moves += 2; z = seg[s_]
            lines.append("G1 " + xy(coord[a1])); moves += 1
            lines.append(f"G1 Z{top + 2:.4f}"); moves += 1
for axis in a.dirs:
    raster(axis)
lines.append("G1 Z12")
Path(a.out).write_text("\n".join(lines) + "\n")
print(json.dumps({"lines": len(lines), "moves": moves, "T_min": float(T.min()), "H_min": float(H.min()),
                  "grid": [len(xs), len(ys)]}))
