"""Reference solution: score the ten ZDOCK poses from the inputs, as the instruction describes.

- Atoms: ATOM records only (HETATM, such as CSO 67, the inhibitor and any water, excluded), heavy
  atoms only. A hydrogen is an atom whose element column (77-78) is H or D or, where the column
  is blank as for the poses' amide hydrogens, whose name starts with H after any leading digits.
- Residues are chain-qualified (chain, number, insertion code); a contact is a pair of heavy atoms,
  one on chain A and one on chain B, at most 5 A apart (no pair lies at exactly 5 A).
- Overlap Score: shared interface residues over the native's 80; Fnat: native atom pairs (by
  residue and atom name) the pose also has, over the native's 1158.
- IRMSD: Kabsch superposition of the pose's C-alpha atoms of the native interface residues onto
  the native's, then the RMSD over those atoms.
Unpacks the archive into a scratch directory below output/ that it removes, writes the CSV with ten
decimals and prints the counts. It copies no answer.
"""

from __future__ import annotations

import csv
import sys
import tarfile
import tempfile
from pathlib import Path

import numpy as np

BASE = Path("/media/user/data/agenthle/life_sciences/zdock_hiv_dimer_interface_scoring_v1/base")
COLUMNS = ["Pose Rank (ZDOCK)", "Overlap Score", "Fnat", "IRMSD", "Final Score", "Final Rank"]


def heavy_atoms(path: Path) -> list[dict]:
    atoms = []
    for line in path.read_text().splitlines():
        if line[:6].strip() != "ATOM":
            continue
        name = line[12:16].strip()
        element = line[76:78].strip() if len(line) >= 78 else ""
        hydrogen = element.upper() in ("H", "D") if element else name.lstrip("0123456789").startswith("H")
        if hydrogen:
            continue
        chain = line[21]
        atoms.append({
            "chain": chain,
            "residue": (chain, int(line[22:26]), line[26].strip()),
            "name": name,
            "xyz": (float(line[30:38]), float(line[38:46]), float(line[46:54])),
        })
    return atoms


def contacts(atoms: list[dict], cutoff: float = 5.0) -> tuple[set, set]:
    a = [atom for atom in atoms if atom["chain"] == "A"]
    b = [atom for atom in atoms if atom["chain"] == "B"]
    xa = np.array([atom["xyz"] for atom in a])
    xb = np.array([atom["xyz"] for atom in b])
    distance = np.sqrt(((xa[:, None, :] - xb[None, :, :]) ** 2).sum(-1))
    pairs, residues = set(), set()
    for i, j in zip(*np.nonzero(distance <= cutoff)):
        pairs.add(((a[i]["residue"], a[i]["name"]), (b[j]["residue"], b[j]["name"])))
        residues.update((a[i]["residue"], b[j]["residue"]))
    return pairs, residues


def kabsch_rmsd(moving: np.ndarray, fixed: np.ndarray) -> float:
    p = moving - moving.mean(0)
    q = fixed - fixed.mean(0)
    u, _, vt = np.linalg.svd(p.T @ q)
    d = np.sign(np.linalg.det(vt.T @ u.T))
    rotation = vt.T @ np.diag([1.0, 1.0, d]) @ u.T
    return float(np.sqrt((((rotation @ p.T).T - q) ** 2).sum(1).mean()))


def alpha_carbons(atoms: list[dict]) -> dict:
    return {atom["residue"]: np.array(atom["xyz"]) for atom in atoms if atom["name"] == "CA"}


def main() -> None:
    native = heavy_atoms(BASE / "input" / "1HVR.pdb")
    native_pairs, native_residues = contacts(native)
    native_ca = alpha_carbons(native)
    rows = []
    out = BASE / "output" / "zdock_interface_scores.csv"
    # The poses are unpacked below output/, as the instruction keeps generated files there.
    with tempfile.TemporaryDirectory(prefix="poses-", dir=out.parent) as scratch:
        with tarfile.open(BASE / "input" / "top_preds.tar.gz") as archive:
            archive.extractall(scratch, filter="data")
        for pose_id in range(1, 11):
            pose = heavy_atoms(Path(scratch) / f"complex.{pose_id}.pdb")
            pairs, residues = contacts(pose)
            pose_ca = alpha_carbons(pose)
            keys = sorted(residue for residue in native_residues if residue in pose_ca)
            irmsd = kabsch_rmsd(np.array([pose_ca[k] for k in keys]), np.array([native_ca[k] for k in keys]))
            overlap = len(residues & native_residues) / len(native_residues)
            fnat = len(pairs & native_pairs) / len(native_pairs)
            rows.append({"pose": pose_id, "overlap": overlap, "fnat": fnat, "irmsd": irmsd,
                         "final": 0.5 * fnat + 0.3 * overlap - 0.2 * (irmsd / 10)})
    for rank, row in enumerate(sorted(rows, key=lambda r: -r["final"]), start=1):
        row["rank"] = rank
    with out.open("w", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(COLUMNS)
        for row in rows:
            writer.writerow([row["pose"], f"{row['overlap']:.10f}", f"{row['fnat']:.10f}", f"{row['irmsd']:.10f}",
                             f"{row['final']:.10f}", row["rank"]])
    print(f"python {sys.version.split()[0]}, numpy {np.__version__}; native: {len(native)} heavy atoms, "
          f"{len(native_residues)} interface residues, {len(native_pairs)} contact pairs")
    for row in rows:
        print(f"pose {row['pose']:2d}: overlap {row['overlap']:.4f} fnat {row['fnat']:.4f} "
              f"irmsd {row['irmsd']:.4f} final {row['final']:.5f} rank {row['rank']}")


if __name__ == "__main__":
    main()
