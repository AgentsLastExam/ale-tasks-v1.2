"""Build check for the QM9 MMFF94 survey image: run as the agent with a scratch HOME.

usage: smoke_test.py <input dir> <scratch dir>
"""
import json
import math
import sys
import tarfile
from pathlib import Path

import matplotlib
import numpy
import pandas
import psutil
import rdkit
from rdkit import Chem
from rdkit.Chem import AllChem

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

inp, scratch = Path(sys.argv[1]), Path(sys.argv[2])
assert rdkit.__version__ == "2026.03.1", rdkit.__version__


def het(mol):
    return [a.GetIdx() for a in mol.GetAtoms() if a.GetSymbol() in ("N", "O", "F")]


# QM9 molecule 138, OCCCO: Phase 1 and Phase 2 as survey_protocol.json fixes them; the expected
# values are the reference's (manylinux wheel), to within last-digit libm differences.
mol = Chem.AddHs(Chem.MolFromSmiles("OCCCO"))
ps = AllChem.ETKDG()
ps.randomSeed = 42
ps.numThreads = 1
assert AllChem.EmbedMolecule(mol, ps) == 0
AllChem.MMFFOptimizeMolecule(mol, mmffVariant="MMFF94", maxIters=200)
i, j = het(mol)
d1 = math.dist(*(mol.GetConformer().GetPositions()[k] for k in (i, j)))
assert abs(d1 - 3.7203341895181516) < 1e-9, d1

mol = Chem.AddHs(Chem.MolFromSmiles("OCCCO"))
ps = AllChem.ETKDGv3()
ps.randomSeed = 42
ps.numThreads = 1
ps.pruneRmsThresh = -1
cids = list(AllChem.EmbedMultipleConfs(mol, 200, ps))
res = AllChem.MMFFOptimizeMoleculeConfs(mol, numThreads=1, maxIters=200, mmffVariant="MMFF94")
best = min(range(len(res)), key=lambda k: (res[k][1], k))
pos = mol.GetConformer(cids[best]).GetPositions()
assert len(cids) == 200
assert abs(math.dist(pos[i], pos[j]) - 2.712281902822263) < 1e-9, math.dist(pos[i], pos[j])
assert abs(res[best][1] - -1.0567800868673127) < 1e-9, res[best][1]

# The archive streams in full, as the instruction asks.
with tarfile.open(inp / "dsgdb9nsd.xyz.tar.bz2", "r:bz2") as tf:
    n = sum(1 for m in tf if m.isfile())
assert n == 133885, n
assert len(json.loads((inp / "uncharacterized_ids.json").read_text())) == 3054
json.loads((inp / "survey_protocol.json").read_text())

# A headless plot.
fig, ax = plt.subplots()
ax.plot(numpy.linspace(2.5, 8.0, 56), numpy.zeros(56))
fig.savefig(scratch / "plot.png")
assert (scratch / "plot.png").stat().st_size > 1000

print("smoke ok: rdkit", rdkit.__version__, "numpy", numpy.__version__, "pandas", pandas.__version__,
      "matplotlib", matplotlib.__version__, "psutil", psutil.__version__, "archive members", n)
