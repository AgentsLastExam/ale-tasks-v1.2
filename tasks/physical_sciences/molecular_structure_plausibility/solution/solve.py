"""Reference solution, run live: flag the implausible structures from their coordinates alone.

A structure is flagged when
- two atoms are closer than 0.5 A (an overlap), or
- GFN2-xTB (tblite) cannot treat it as a neutral closed-shell molecule (the calculation fails), or
- relaxing it with GFN2-xTB, from coordinates shaken by 0.05 A so that a symmetric saddle such as
  a planar allene can fall, either changes its covalent connectivity (bonds at 1.2 times the sum
  of covalent radii) or lowers its energy by more than 40 kcal/mol.
A conformer, rotamer or strained but stable molecule relaxes within its own bonding and loses far
less: across the 48 plausible inputs at most 25 kcal/mol (the strained bicyclic alkene
20779670); the two shape-only defects lose 65 (planar allene 136273) and 94 (tetrahedral SF4
24555) kcal/mol.
"""

import itertools
import sys
from pathlib import Path

import numpy as np
from ase.io import read
from ase.optimize import BFGS
from rdkit import Chem
from tblite.ase import TBLite

BASE = Path("/media/user/data/agenthle/physical_sciences/molecular_structure_plausibility/base")
KCAL_PER_EV = 23.0605
PT = Chem.GetPeriodicTable()


def bonds(symbols, positions):
    radii = [PT.GetRcovalent(PT.GetAtomicNumber(s)) for s in symbols]
    return {
        (i, j)
        for i, j in itertools.combinations(range(len(symbols)), 2)
        if np.linalg.norm(positions[i] - positions[j]) < 1.2 * (radii[i] + radii[j])
    }


def implausible(path: Path) -> str:
    atoms = read(path)
    x = atoms.get_positions()
    d = np.linalg.norm(x[:, None] - x[None], axis=2) + np.eye(len(atoms)) * 99
    if d.min() < 0.5:
        return f"overlap {d.min():.3f} A"
    electrons = sum(atoms.get_atomic_numbers())
    atoms.calc = TBLite(method="GFN2-xTB", charge=0, multiplicity=1 + electrons % 2, verbosity=0)
    try:
        e0 = atoms.get_potential_energy()
        atoms.set_positions(x + np.random.default_rng(0).normal(scale=0.05, size=x.shape))
        BFGS(atoms, logfile=None).run(fmax=0.02, steps=600)
        drop = (e0 - atoms.get_potential_energy()) * KCAL_PER_EV
    except Exception as exc:  # noqa: BLE001 - xTB failing is itself the finding
        return f"GFN2-xTB fails: {str(exc)[:60]}"
    symbols = atoms.get_chemical_symbols()
    if bonds(symbols, x) != bonds(symbols, atoms.get_positions()):
        return f"connectivity changes on relaxation (drop {drop:.1f} kcal/mol)"
    if drop > 40:
        return f"relaxation lowers the energy by {drop:.1f} kcal/mol"
    return ""


def main() -> None:
    flagged = []
    for path in sorted((BASE / "input" / "xyz_files").glob("*.xyz")):
        why = implausible(path)
        print(f"{path.name}: {why or 'plausible'}", file=sys.stderr, flush=True)
        if why:
            flagged.append(path.name)
    out = BASE / "output" / "problematic_structures.txt"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("".join(f"{name}\n" for name in flagged))
    print(f"{len(flagged)} flagged: {', '.join(flagged)}", file=sys.stderr)


if __name__ == "__main__":
    main()
