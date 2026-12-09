"""Deterministic Gaussian subsets of the input PLY, no refinement (plyfile; every property kept),
as an agent would write them; or the whole input with its header count edited.
usage: prune.py <input.ply> <output.ply> <variant>
  opac60    opacity top 761,274 (the 40% limit)   opac60p1  opacity top 761,275
  opac20    opacity top 253,758 (the 80% limit)   opac20p1  opacity top 253,759
  rand60    random 761,274 (seed 0)               trunc60   the first 761,274 records
  luna50    opacity x mean scale top 634,395 (R16's ranking)   luna20  the same ranking, top 253,758
  header_count:<n>  the input's bytes with 'element vertex <n>' in its header"""

import sys
import numpy as np
from plyfile import PlyData, PlyElement

src, dst, variant = sys.argv[1:4]
if variant.startswith("header_count:"):
    data = open(src, "rb").read()
    end = data.index(b"end_header\n")
    head = b"\n".join(
        b"element vertex " + variant.split(":")[1].encode()
        if line.startswith(b"element vertex ")
        else line
        for line in data[:end].split(b"\n")
    )
    open(dst, "wb").write(head + data[end:])
    sys.exit()
v = PlyData.read(src)["vertex"].data
n = len(v)
assert n == 1268790, n
opacity = v["opacity"].astype(np.float64)
order = np.argsort(-opacity, kind="stable")
if variant.startswith("opac"):
    keep = {"opac60": 761274, "opac60p1": 761275, "opac20": 253758, "opac20p1": 253759}[variant]
    idx = np.sort(order[:keep])
elif variant == "rand60":
    idx = np.sort(np.random.default_rng(0).choice(n, 761274, replace=False))
elif variant == "trunc60":
    idx = np.arange(761274)
elif variant in ("luna50", "luna20"):
    scale = np.stack([v["scale_0"], v["scale_1"], v["scale_2"]], 1).astype(np.float64)
    score = 1 / (1 + np.exp(-opacity)) * np.exp(scale.mean(1))
    idx = np.sort(np.argsort(-score, kind="stable")[: n // 2 if variant == "luna50" else 253758])
else:
    sys.exit(f"unknown variant {variant}")
PlyData([PlyElement.describe(v[idx], "vertex")]).write(dst)
print(variant, len(idx), "Gaussians")
