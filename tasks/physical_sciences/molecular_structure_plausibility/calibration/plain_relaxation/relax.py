"""Calibration probe, run live: a GFN2-xTB relaxation route.

usage: python relax.py <xyz_dir> <output> [shake]
Flag a structure when two atoms are closer than 0.5 A, when GFN2-xTB (tblite) fails on it, or
when a BFGS relaxation (fmax 0.01 eV/A) lowers its energy by more than 40 kcal/mol. Without
shake the relaxation starts straight from the given coordinates; with shake (A) they are first
shaken by Gaussian noise of that size (seed 0). The planar allene 136273 (every z exactly 0) sits
on a planar saddle: started straight from the file the relaxation stays there and loses only
4.9 kcal/mol; shaken by 0.05 A it falls to the twisted minimum and loses 65.
"""

import sys
from pathlib import Path

import numpy as np
from ase.io import read
from ase.optimize import BFGS
from tblite.ase import TBLite

SHAKE = float(sys.argv[3]) if len(sys.argv) > 3 else 0.0


def flagged(path: Path) -> bool:
    atoms = read(path)
    x = atoms.get_positions()
    d = np.linalg.norm(x[:, None] - x[None], axis=2) + np.eye(len(atoms)) * 99
    if d.min() < 0.5:
        return True
    atoms.calc = TBLite(method="GFN2-xTB", charge=0, multiplicity=1 + sum(atoms.get_atomic_numbers()) % 2, verbosity=0)
    try:
        e0 = atoms.get_potential_energy()
        if SHAKE:
            atoms.set_positions(x + np.random.default_rng(0).normal(scale=SHAKE, size=x.shape))
        BFGS(atoms, logfile=None).run(fmax=0.01, steps=1000)
        drop = (e0 - atoms.get_potential_energy()) * 23.0605
    except Exception:  # noqa: BLE001 - a failed calculation is flagged
        return True
    print(f"{path.name}: {drop:.1f} kcal/mol", file=sys.stderr)
    return drop > 40


xyz_dir, out = Path(sys.argv[1]), Path(sys.argv[2])
names = [p.name for p in sorted(xyz_dir.glob("*.xyz")) if flagged(p)]
out.write_text("".join(f"{n}\n" for n in names))
print("flagged:", names, file=sys.stderr)
