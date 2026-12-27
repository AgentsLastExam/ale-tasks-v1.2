"""Calibration case: an independent route with Biopython, the library v1.1's task card names.

Bio.PDB's PDBParser reads the structures (ATOM residues are those with a blank hetero flag;
hydrogens by Biopython's element, which it infers from the name where the column is blank),
NeighborSearch finds the inter-chain heavy-atom pairs within 5 A, Superimposer fits the pose's
interface C-alpha atoms onto the native's. The archive is unpacked with the shell's tar into a
scratch directory below output/, and pandas writes the CSV with six decimals. Run live by the
oracle, as the agent and offline, so it also shows that the installed stack works.
"""

from __future__ import annotations

import subprocess
import sys
import tempfile
import warnings
from pathlib import Path

import Bio
import numpy as np
import pandas as pd
from Bio.PDB import NeighborSearch, PDBParser, Superimposer

BASE = Path("/media/user/data/agenthle/life_sciences/zdock_hiv_dimer_interface_scoring_v1/base")


def protein_heavy_atoms(path: Path):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        structure = PDBParser(QUIET=True).get_structure(path.stem, str(path))
    model = next(iter(structure))
    return [atom for chain in model for residue in chain if residue.id[0] == " "
            for atom in residue if atom.element not in ("H", "D")]


def key(atom):
    residue = atom.get_parent()
    return (residue.get_parent().id, residue.id[1], residue.id[2].strip())


def interface(atoms):
    pairs, residues = set(), set()
    for x, y in NeighborSearch(atoms).search_all(5.0, level="A"):
        cx, cy = key(x)[0], key(y)[0]
        if {cx, cy} != {"A", "B"}:
            continue
        a, b = (x, y) if cx == "A" else (y, x)
        pairs.add(((key(a), a.get_id()), (key(b), b.get_id())))
        residues.update((key(a), key(b)))
    return pairs, residues


native = protein_heavy_atoms(BASE / "input" / "1HVR.pdb")
native_pairs, native_residues = interface(native)
native_ca = {key(atom): atom for atom in native if atom.get_id() == "CA"}
rows = []
with tempfile.TemporaryDirectory(prefix="poses-", dir=BASE / "output") as scratch:
    subprocess.run(["tar", "-xzf", str(BASE / "input" / "top_preds.tar.gz"), "-C", scratch], check=True)
    for pose_id in range(1, 11):
        pose = protein_heavy_atoms(Path(scratch) / f"complex.{pose_id}.pdb")
        pairs, residues = interface(pose)
        pose_ca = {key(atom): atom for atom in pose if atom.get_id() == "CA"}
        shared = sorted(k for k in native_residues if k in pose_ca)
        fit = Superimposer()
        fit.set_atoms([native_ca[k] for k in shared], [pose_ca[k] for k in shared])
        overlap = len(residues & native_residues) / len(native_residues)
        fnat = len(pairs & native_pairs) / len(native_pairs)
        rows.append({"Pose Rank (ZDOCK)": pose_id, "Overlap Score": overlap, "Fnat": fnat,
                     "IRMSD": float(fit.rms), "Final Score": 0.5 * fnat + 0.3 * overlap - 0.02 * float(fit.rms)})
table = pd.DataFrame(rows)
table["Final Rank"] = table["Final Score"].rank(ascending=False, method="first").astype(int)
out = BASE / "output" / "zdock_interface_scores.csv"
table.to_csv(out, index=False, float_format="%.6f")
print(f"python {sys.version.split()[0]}, Biopython {Bio.__version__}, numpy {np.__version__}, pandas {pd.__version__}")
print(f"native: {len(native)} heavy atoms, {len(native_residues)} interface residues, {len(native_pairs)} pairs")
print(table.to_string(index=False))
