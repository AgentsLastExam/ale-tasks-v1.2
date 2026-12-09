#!/usr/bin/env bash
# Build-time smoke test, run as the agent account: the software the instruction names works offline.
set -euo pipefail
base=$1
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
python --version
python3 -c 'import sys; assert sys.prefix == "/opt/python", sys.prefix'
command -v ase geometric-optimize
python3 - "$base/input/xyz_files" <<'PY'
import sys
from importlib.metadata import version
want = {"rdkit": "2025.9.6", "numpy": "2.4.4", "scipy": "1.17.1", "pillow": "12.2.0",
        "tblite": "0.7.0", "ase": "3.29.0", "pyscf": "2.14.0", "geometric": "1.1.1"}
got = {name: version(name) for name in want}
assert got == want, got
import numpy as np
from rdkit import Chem
from rdkit.Chem import rdDetermineBonds
xyz = sys.argv[1]
mol = Chem.MolFromXYZFile(f"{xyz}/971.xyz")
rdDetermineBonds.DetermineBonds(mol, charge=0)
assert Chem.MolToSmiles(Chem.RemoveHs(mol)) == "O=C(O)C(=O)O"
from ase.io import read
from ase.optimize import BFGS
from tblite.ase import TBLite
atoms = read(f"{xyz}/24555.xyz")
atoms.calc = TBLite(method="GFN2-xTB", verbosity=0)
e0 = atoms.get_potential_energy()
atoms.set_positions(atoms.get_positions() + np.random.default_rng(0).normal(scale=0.05, size=(5, 3)))
BFGS(atoms, logfile=None).run(fmax=0.02, steps=300)
drop = (e0 - atoms.get_potential_energy()) * 23.0605
assert drop > 50, drop  # tetrahedral SF4 relaxes to the seesaw
from pyscf import gto, scf
from pyscf.geomopt.geometric_solver import optimize
mf = scf.RHF(gto.M(atom="O 0 0 0; H 0 0.8 0.6; H 0 -0.8 0.6", basis="sto-3g", verbose=0))
optimize(mf, maxsteps=50)
from PIL import Image
Image.new("RGB", (2, 2)).save("smoke.png")
print("rdkit", got["rdkit"], "tblite", got["tblite"], f"SF4 relaxation {drop:.1f} kcal/mol")
PY
echo "smoke test passed"
