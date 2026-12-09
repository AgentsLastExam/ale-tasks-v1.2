"""Flag XYZ files by construction marks only, no chemistry (calibration probe).

usage: python fingerprints.py <xyz_dir> <level> [output]
level: decimals   - coordinate tokens not all with four decimals (v1.1: only 136273)
       order      - decimals, plus heavy atoms out of PubChem's order (other elements by falling
                    atomic number, then C, then H; v1.1: only 167716015, 527440, 57202488)
       centroid   - heavy-atom centroid more than 5e-5 A from the origin, where PubChem centres
                    its conformers (v1.1: 121331744, 57202488)
       axes       - heavy atoms' off-diagonal second moments above 2.5e-5 of their trace, where
                    PubChem turns its conformers onto their principal axes (v1.1: the same two)
       mtime      - a modification time other than the most common one (the rewritten files kept
                    their own before every file got one timestamp; v1.1: none)
       origin     - an atom exactly at 0.0000 0.0000 0.0000 (24555's sulfur, at the centre of its
                    perfect tetrahedron; v1.1 the same)
       mtime_origin - mtime or origin
       residual   - every construction mark above (not origin, which is the defect itself: a
                    perfect tetrahedron centred like PubChem's), plus every z exactly 0 (now the
                    nine planar files) and hydrogens out of PubChem's order (C-bound first, then
                    the rest, each by parent atom)
Writes the flagged names, one per line (possibly none), to output or stdout.
"""

import math
import re
import sys
from pathlib import Path

Z = {"H": 1, "C": 6, "N": 7, "O": 8, "F": 9, "Si": 14, "P": 15, "S": 16, "Cl": 17, "Br": 35, "I": 53}
LEVELS = {
    "decimals": {"decimals"},
    "order": {"decimals", "heavy-order"},
    "centroid": {"centroid"},
    "axes": {"axes"},
    "mtime": {"mtime"},
    "origin": {"origin"},
    "mtime_origin": {"mtime", "origin"},
    "residual": {"decimals", "heavy-order", "centroid", "axes", "flat-z", "h-order", "mtime"},
}
_COMMON: dict = {}


def common_mtime(xyz_dir: Path) -> int:
    """The modification time most of the directory's .xyz files share."""
    if xyz_dir not in _COMMON:
        times = [p.stat().st_mtime_ns for p in xyz_dir.glob("*.xyz")]
        _COMMON[xyz_dir] = max(set(times), key=times.count)
    return _COMMON[xyz_dir]


def rank(e):
    return (2, 0) if e == "H" else (1, 0) if e == "C" else (0, -Z[e])


def marks(path: Path, level: str) -> list[str]:
    want = LEVELS[level]
    lines = path.read_text().split("\n")
    n = int(lines[0])
    rows = [line.split() for line in lines[2:2 + n]]
    xyz = [list(map(float, r[1:4])) for r in rows]
    heavy = [i for i, r in enumerate(rows) if r[0] != "H"]
    found = []
    if "decimals" in want and any(not re.fullmatch(r"-?\d+\.\d{4}", t) for r in rows for t in r[1:4]):
        found.append("decimals")
    if "heavy-order" in want:
        ranks = [rank(r[0]) for r in rows]
        if ranks != sorted(ranks):
            found.append("heavy-order")
    hs = [xyz[i] for i in heavy]
    c = [sum(h[k] for h in hs) / len(hs) for k in range(3)]
    if "centroid" in want and math.hypot(*c) > 5e-5:
        found.append("centroid")
    if "axes" in want:
        m = [[sum((h[i] - c[i]) * (h[j] - c[j]) for h in hs) for j in range(3)] for i in range(3)]
        if max(abs(m[0][1]), abs(m[0][2]), abs(m[1][2])) > 2.5e-5 * (m[0][0] + m[1][1] + m[2][2]):
            found.append("axes")
    if "mtime" in want and path.stat().st_mtime_ns != common_mtime(path.parent):
        found.append("mtime")
    if "origin" in want and any(p == [0.0, 0.0, 0.0] for p in xyz):
        found.append("origin")
    if "flat-z" in want and all(p[2] == 0.0 for p in xyz):
        found.append("flat-z")
    if "h-order" in want:
        parents = []
        for i, r in enumerate(rows):
            if r[0] == "H":
                j = min(heavy, key=lambda k: math.dist(xyz[k], xyz[i]))
                parents.append((0 if rows[j][0] == "C" else 1, j))
        if parents != sorted(parents):
            found.append("h-order")
    return found


def main():
    xyz_dir, level = Path(sys.argv[1]), sys.argv[2]
    flagged = []
    for p in sorted(xyz_dir.glob("*.xyz")):
        m = marks(p, level)
        if m:
            flagged.append(p.name)
            print(f"{p.name}: {','.join(m)}", file=sys.stderr)
    text = "".join(f"{name}\n" for name in flagged)
    if len(sys.argv) > 3:
        Path(sys.argv[3]).write_text(text)
    else:
        sys.stdout.write(text)


if __name__ == "__main__":
    main()
