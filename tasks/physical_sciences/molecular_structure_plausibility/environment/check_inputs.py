"""Build check of the staged structures: v1.1's geometry, one layout, one atom order, PubChem's frame, one timestamp.

usage: python check_inputs.py <v1.1 xyz_files> <staged xyz_files> [--no-xtb]

v1.1's inputs carried construction marks, all on key files: 136273.xyz alone had 2- and 3-decimal
tokens and was the only planar file with every z exactly 0 (the eight other planar PubChem
conformers carry up to 4e-4 A of z noise); 167716015, 527440 and 57202488 alone broke the atom
order the other 51 files follow; and 121331744 and 57202488 alone were off PubChem's frame
(heavy-atom centroid at the origin, heavy atoms' second moments diagonal). The overrides rewrite
those files and the eight other planar ones, and the image gives every file one timestamp (a
rewritten file would otherwise keep its own). This check fails the build unless every staged
file
- has the same name as one of v1.1's 54 and v1.1's structure, its defect included:
  - the nine planar files (136273, 10150204, 101688416, 10568, 19986930, 23235945, 53647861,
    85841142, 971): v1.1's labels, x and y, and z exactly 0, within 0.0005 A of v1.1's z;
  - 121331744.xyz and 57202488.xyz, moved rigidly into the frame: the same elements and, pair by
    pair of elements, the same interatomic distances within 0.0003 A (4-decimal rounding);
  - every other file: the same atoms, label for label and coordinate for coordinate;
- is written the same way: the atom count, the CID (the file name) as the comment line, one line
  per atom of the element, two spaces and three coordinates with exactly four decimals, two
  spaces apart, LF line ends and one final newline;
- lists its atoms in PubChem's order: other elements by falling atomic number, then carbon,
  then hydrogen;
- sits in PubChem's frame within rounding: heavy-atom centroid within 5e-5 A of the origin and
  heavy-atom off-diagonal second moments within 2.5e-5 of their trace (the untouched files reach
  4.0e-5 A and 2.1e-5);
- shares one modification time with the other 53;
and only the nine planar files have a coordinate that is exactly 0 for every atom, and
136273.xyz's allene still has coplanar CF2 and CH2 ends and is still far from a minimum: a
GFN2-xTB relaxation (tblite) from coordinates shaken by 0.05 A lowers its energy by more than
40 kcal/mol and twists the ends to more than 80 degrees.
"""

import itertools
import math
import re
import sys
from collections import Counter
from pathlib import Path

Z = {"H": 1, "C": 6, "N": 7, "O": 8, "F": 9, "Si": 14, "P": 15, "S": 16, "Cl": 17, "Br": 35, "I": 53}
ATOM = re.compile(r"([A-Z][a-z]?)  (-?\d+\.\d{4})  (-?\d+\.\d{4})  (-?\d+\.\d{4})")


PLANAR = {f"{c}.xyz" for c in ("136273", "10150204", "101688416", "10568", "19986930", "23235945", "53647861", "85841142", "971")}


def atoms(path: Path) -> list[tuple[str, float, float, float]]:
    lines = path.read_text(encoding="ascii").split("\n")
    n = int(lines[0])
    return [(s[0], *map(float, s[1:4])) for s in (line.split() for line in lines[2:2 + n])]


def rank(element: str) -> tuple[int, int]:
    return (2, 0) if element == "H" else (1, 0) if element == "C" else (0, -Z[element])


def frame_residuals(rows) -> tuple[float, float]:
    """Heavy-atom centroid distance from the origin and largest off-diagonal second moment / trace."""
    hs = [a[1:] for a in rows if a[0] != "H"]
    c = [sum(h[i] for h in hs) / len(hs) for i in range(3)]
    m = [[sum((h[i] - c[i]) * (h[j] - c[j]) for h in hs) for j in range(3)] for i in range(3)]
    return math.hypot(*c), max(abs(m[0][1]), abs(m[0][2]), abs(m[1][2])) / (m[0][0] + m[1][1] + m[2][2])


def distances(rows) -> dict[tuple[str, str], list[float]]:
    out: dict[tuple[str, str], list[float]] = {}
    for a, b in itertools.combinations(rows, 2):
        out.setdefault(tuple(sorted((a[0], b[0]))), []).append(math.dist(a[1:], b[1:]))
    return {k: sorted(v) for k, v in out.items()}


def check_format(path: Path) -> None:
    data = path.read_bytes()
    assert b"\r" not in data and data.endswith(b"\n") and not data.endswith(b"\n\n"), f"{path.name}: line ends"
    lines = data.decode("ascii").split("\n")[:-1]
    assert lines[0] == str(len(lines) - 2), f"{path.name}: atom count"
    assert lines[1] == path.stem, f"{path.name}: comment line"
    elements = []
    for line in lines[2:]:
        match = ATOM.fullmatch(line)
        assert match and match.group(1) in Z, f"{path.name}: atom line {line!r}"
        assert "-0.0000" not in match.groups(), f"{path.name}: negative zero in {line!r}"
        elements.append(match.group(1))
    ranks = [rank(e) for e in elements]
    assert ranks == sorted(ranks), f"{path.name}: atom order {elements}"


def interplane_angle(path_or_positions) -> float:
    a = atoms(path_or_positions) if isinstance(path_or_positions, Path) else path_or_positions
    f1, f2, c1, _, c3, h1, h2 = (a[i][-3:] for i in range(7))
    sub = lambda u, v: [u[i] - v[i] for i in range(3)]
    cross = lambda u, v: [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
    n1, n2 = cross(sub(f1, c1), sub(f2, c1)), cross(sub(h1, c3), sub(h2, c3))
    cos = abs(sum(x * y for x, y in zip(n1, n2))) / math.hypot(*n1) / math.hypot(*n2)
    return math.degrees(math.acos(min(1.0, cos)))


def allene_relaxation(path: Path) -> tuple[float, float]:
    """GFN2-xTB energy drop (kcal/mol) and end-plane angle after relaxing the shaken allene."""
    import numpy as np
    from ase.io import read
    from ase.optimize import BFGS
    from tblite.ase import TBLite

    mol = read(path)
    mol.calc = TBLite(method="GFN2-xTB", charge=0, multiplicity=1, verbosity=0)
    e0 = mol.get_potential_energy()
    x = mol.get_positions()
    mol.set_positions(x + np.random.default_rng(0).normal(scale=0.05, size=x.shape))
    BFGS(mol, logfile=None).run(fmax=0.02, steps=600)
    drop = (e0 - mol.get_potential_energy()) * 23.0605
    return drop, interplane_angle([tuple(p) for p in mol.get_positions()])


def main() -> None:
    v11, staged = Path(sys.argv[1]), Path(sys.argv[2])
    names = sorted(p.name for p in staged.iterdir())
    assert names == sorted(p.name for p in v11.iterdir()) and len(names) == 54, "file names"
    for name in names:
        new, old = atoms(staged / name), atoms(v11 / name)
        if name in PLANAR:
            assert [a[:3] for a in new] == [a[:3] for a in old], f"{name}: labels or x, y differ from v1.1"
            assert all(a[3] == 0.0 and abs(a[3] - b[3]) <= 0.0005 for a, b in zip(new, old)), f"{name}: z not 0 or moved too far"
        elif name in ("121331744.xyz", "57202488.xyz"):
            dn, do = distances(new), distances(old)
            assert dn.keys() == do.keys() and all(
                len(dn[k]) == len(do[k]) and all(abs(p - q) <= 0.0003 for p, q in zip(dn[k], do[k])) for k in dn
            ), f"{name}: interatomic distances differ from v1.1"
        else:
            assert Counter(new) == Counter(old), f"{name}: atoms differ from v1.1"
        check_format(staged / name)
        centre, off = frame_residuals(new)
        assert centre <= 5e-5 and off <= 2.5e-5, f"{name}: off PubChem's frame (centroid {centre:.1e} A, moment {off:.1e})"
        flat_axes = [axis for axis in (1, 2, 3) if all(a[axis] == 0.0 for a in new)]
        assert flat_axes == ([3] if name in PLANAR else []), f"{name}: coordinates {flat_axes} exactly 0 for every atom"
    mtimes = {(staged / name).stat().st_mtime_ns for name in names}
    assert len(mtimes) == 1, f"the input files carry {len(mtimes)} different modification times"
    assert [a[0] for a in atoms(staged / "136273.xyz")] == ["F", "F", "C", "C", "C", "H", "H"]
    angle = interplane_angle(staged / "136273.xyz")
    assert angle < 1.0, f"136273: allene ends {angle:.3f} degrees apart"
    if "--no-xtb" not in sys.argv:
        drop, twisted = allene_relaxation(staged / "136273.xyz")
        assert drop > 40 and twisted > 80, f"136273: relaxation {drop:.1f} kcal/mol, ends at {twisted:.1f} degrees"
        print(f"check_inputs: 136273 ends {angle:.3f} degrees apart; relaxing lowers it {drop:.1f} kcal/mol, ends at {twisted:.1f} degrees")
    print(f"check_inputs: {len(names)} structures, v1.1 geometry, uniform format, atom order, frame and timestamp")


if __name__ == "__main__":
    main()
