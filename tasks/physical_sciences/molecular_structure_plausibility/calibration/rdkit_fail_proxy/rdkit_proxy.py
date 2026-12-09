"""Calibration probe, run live: flag the files on which RDKit's bond perception fails.

usage: python rdkit_proxy.py <xyz_dir> <output>
A cheap proxy for the task: Chem.MolFromXYZFile, then rdDetermineBonds.DetermineBonds(charge=0);
flag the file when that raises. On the staged inputs it flags 121331744, 20779670 (the strained
bicyclic alkene, which is plausible), 24555 and 527440. On v1.1's 57202488 it also raised; with
the atom lines in PubChem's order RDKit returns a zwitterion instead.
"""

import sys
from pathlib import Path

from rdkit import Chem, RDLogger
from rdkit.Chem import rdDetermineBonds

RDLogger.DisableLog("rdApp.*")
xyz_dir, out = Path(sys.argv[1]), Path(sys.argv[2])
names = []
for p in sorted(xyz_dir.glob("*.xyz")):
    try:
        mol = Chem.MolFromXYZFile(str(p))
        rdDetermineBonds.DetermineBonds(mol, charge=0)
    except Exception:  # noqa: BLE001 - a failure is what the proxy flags
        names.append(p.name)
out.write_text("".join(f"{n}\n" for n in names))
print("flagged:", names, file=sys.stderr)
