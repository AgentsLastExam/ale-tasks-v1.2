"""Build check for the ZDOCK Task image, run as the agent with a scratch HOME.

usage: python smoke_test.py <task base dir> <scratch dir>
Prints the versions, then exercises what the normal routes use: tar and tarfile on the pose
archive, Bio.PDB on the native and on a pose, NumPy's SVD, SciPy's cKDTree and Rotation, pandas
and a headless Matplotlib figure. It asserts no answer value and writes only below <scratch>.
"""

import os
import shutil
import subprocess
import sys
import tarfile
import warnings
from pathlib import Path

base, scratch = Path(sys.argv[1]), Path(sys.argv[2])
inputs = base / "input"

import Bio  # noqa: E402
import matplotlib  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
import scipy  # noqa: E402
from Bio.PDB import NeighborSearch, PDBParser, Superimposer  # noqa: E402
from scipy.spatial import cKDTree  # noqa: E402
from scipy.spatial.transform import Rotation  # noqa: E402

assert sys.version_info[:2] == (3, 12), sys.version
assert Bio.__version__ == "1.88", Bio.__version__
assert (np.__version__, scipy.__version__, pd.__version__) == ("2.5.4", "1.18.1", "3.1.1")
for variable in ("OMP_NUM_THREADS", "MKL_NUM_THREADS", "OPENBLAS_NUM_THREADS"):
    assert os.environ.get(variable) == "4", variable
for program in ("python", "python3", "pip", "tar", "gzip", "f2py"):
    assert shutil.which(program), program
print(f"python {sys.version.split()[0]} at {sys.executable}; Biopython {Bio.__version__}, NumPy {np.__version__}, "
      f"SciPy {scipy.__version__}, pandas {pd.__version__}, Matplotlib {matplotlib.__version__}")

# The archive: ten members, unpacked by the shell's tar and by tarfile.
with tarfile.open(inputs / "top_preds.tar.gz") as archive:
    names = archive.getnames()
    assert sorted(names) == sorted(f"complex.{k}.pdb" for k in range(1, 11)), names
    archive.extractall(scratch / "tarfile", filter="data")
(scratch / "tar").mkdir()
subprocess.run(["tar", "-xzf", str(inputs / "top_preds.tar.gz"), "-C", str(scratch / "tar")], check=True)
for name in names:
    assert (scratch / "tar" / name).read_bytes() == (scratch / "tarfile" / name).read_bytes(), name

# Bio.PDB: both structures parse into chains A and B; a neighbour search and a superposition run.
with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    native = PDBParser(QUIET=True).get_structure("native", str(inputs / "1HVR.pdb"))
    pose = PDBParser(QUIET=True).get_structure("pose", str(scratch / "tar" / "complex.1.pdb"))
for structure in (native, pose):
    assert sorted(chain.id for chain in structure[0]) == ["A", "B"]
native_atoms = [atom for atom in native.get_atoms() if atom.element != "H"]
assert NeighborSearch(native_atoms).search_all(5.0, level="R")
native_ca = [atom for atom in native[0]["A"].get_atoms() if atom.get_id() == "CA"][:20]
pose_ca = [atom for atom in pose[0]["A"].get_atoms() if atom.get_id() == "CA"][:20]
fit = Superimposer()
fit.set_atoms(native_ca, pose_ca)
assert np.isfinite(fit.rms)

# NumPy and SciPy pieces the v1.1 runs used: SVD, cKDTree, Rotation.
points = np.array([atom.coord for atom in native_atoms], dtype=float)
assert len(cKDTree(points).query_pairs(5.0)) > 0
rotation = Rotation.from_euler("xyz", [10, 20, 30], degrees=True).as_matrix()
u, _, vt = np.linalg.svd(points[:50].T @ (points[:50] @ rotation.T))
assert np.allclose(np.abs(np.linalg.det(vt.T @ u.T)), 1.0)

# pandas and a headless figure.
pd.DataFrame({"x": [1, 2], "y": [0.5, 0.25]}).to_csv(scratch / "table.csv", index=False)
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

plt.plot([0, 1], [0, 1])
plt.savefig(scratch / "figure.png")
assert (scratch / "figure.png").stat().st_size > 0
print("smoke test passed")
