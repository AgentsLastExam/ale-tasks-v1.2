from pathlib import Path
import csv
import tarfile

import numpy as np


BASE = Path(__file__).resolve().parent.parent
INPUT = BASE / "input"
OUTPUT = BASE / "output"
CUTOFF_SQUARED = 25.0
COLUMNS = [
    "Pose Rank (ZDOCK)",
    "Overlap Score",
    "Fnat",
    "IRMSD",
    "Final Score",
    "Final Rank",
]


def read_heavy_atoms(path):
    atoms = {}
    residue_names = {}
    for line in path.read_text().splitlines():
        if line[:6] != "ATOM  ":
            continue
        chain = line[21]
        if chain not in {"A", "B"}:
            continue
        name = line[12:16].strip()
        element = line[76:78].strip().upper()
        if not element:
            element = name.lstrip("0123456789")[0].upper()
        if element in {"H", "D", "T"}:
            continue
        if line[16] != " ":
            raise ValueError(f"Unexpected alternate conformer in {path}")
        residue = (chain, int(line[22:26]), line[26])
        key = (*residue, name)
        if key in atoms:
            raise ValueError(f"Duplicate atom {key} in {path}")
        residue_names[residue] = line[17:20]
        atoms[key] = np.array(
            [float(line[start:start + 8]) for start in (30, 38, 46)]
        )
    assert atoms and all(np.isfinite(x).all() for x in atoms.values())
    return atoms, residue_names


def contacts_and_interface(atoms):
    a_keys = sorted(key for key in atoms if key[0] == "A")
    b_keys = sorted(key for key in atoms if key[0] == "B")
    a = np.array([atoms[key] for key in a_keys])
    b = np.array([atoms[key] for key in b_keys])
    differences = a[:, None, :] - b[None, :, :]
    squared = np.einsum("ijk,ijk->ij", differences, differences)
    rows, cols = np.nonzero(squared <= CUTOFF_SQUARED)
    contacts = {(a_keys[i], b_keys[j]) for i, j in zip(rows, cols)}
    residues = {key[:3] for pair in contacts for key in pair}
    return contacts, residues


def interface_rmsd(predicted, native):
    p = predicted - predicted.mean(axis=0)
    q = native - native.mean(axis=0)
    u, singular, vt = np.linalg.svd(p.T @ q)
    correction = np.eye(3)
    correction[2, 2] = np.linalg.det(u @ vt)
    rotation = u @ correction @ vt
    assert np.isclose(np.linalg.det(rotation), 1.0)
    rmsd = float(np.sqrt(np.mean(np.sum((p @ rotation - q) ** 2, axis=1))))

    # Check the explicit fit against the closed-form minimum squared error.
    minimum_sse = (
        np.sum(p * p) + np.sum(q * q)
        - 2 * np.sum(singular * np.diag(correction))
    )
    assert np.isclose(rmsd**2, max(0.0, minimum_sse) / len(p), atol=1e-10)
    return rmsd


def main():
    pose_dir = OUTPUT / "poses"
    pose_dir.mkdir(exist_ok=True)
    expected = {f"complex.{rank}.pdb" for rank in range(1, 11)}
    with tarfile.open(INPUT / "top_preds.tar.gz", "r:gz") as archive:
        members = archive.getmembers()
        assert len(members) == 10
        assert {member.name for member in members} == expected
        assert all(member.isfile() for member in members)
        archive.extractall(pose_dir, members=members, filter="data")

    native, native_names = read_heavy_atoms(INPUT / "1HVR.pdb")
    native_contacts, native_interface = contacts_and_interface(native)
    assert native_contacts and native_interface
    ca_keys = [(*residue, "CA") for residue in sorted(native_interface)]
    native_ca = np.array([native[key] for key in ca_keys])
    assert interface_rmsd(native_ca, native_ca) < 1e-10
    angle = 0.71
    rotation = np.array([
        [np.cos(angle), -np.sin(angle), 0],
        [np.sin(angle), np.cos(angle), 0],
        [0, 0, 1],
    ])
    assert interface_rmsd(native_ca @ rotation + [8, -3, 4], native_ca) < 1e-10

    print(f"Native heavy atoms: {len(native)}")
    print(f"Native heavy-atom contacts: {len(native_contacts)}")
    for chain in ("A", "B"):
        residues = sorted(r[1] for r in native_interface if r[0] == chain)
        print(f"Native chain {chain} interface ({len(residues)}): {residues}")

    rows = []
    for rank in range(1, 11):
        predicted, predicted_names = read_heavy_atoms(
            pose_dir / f"complex.{rank}.pdb"
        )
        assert predicted.keys() == native.keys()
        assert predicted_names == native_names
        contacts, interface = contacts_and_interface(predicted)
        recovered = len(contacts & native_contacts)

        # Independently count recovery directly over native atom pairs.
        direct_recovery = sum(
            np.dot(predicted[a] - predicted[b], predicted[a] - predicted[b])
            <= CUTOFF_SQUARED
            for a, b in native_contacts
        )
        assert recovered == direct_recovery
        overlap = len(interface & native_interface) / len(native_interface)
        fnat = recovered / len(native_contacts)
        predicted_ca = np.array([predicted[key] for key in ca_keys])
        irmsd = interface_rmsd(predicted_ca, native_ca)
        score = 0.5 * fnat + 0.3 * overlap - 0.2 * (irmsd / 10)
        assert 0 <= overlap <= 1 and 0 <= fnat <= 1
        rows.append({
            "Pose Rank (ZDOCK)": rank,
            "Overlap Score": overlap,
            "Fnat": fnat,
            "IRMSD": irmsd,
            "Final Score": score,
        })
        print(
            f"Pose {rank}: interface={len(interface)}, "
            f"overlap={len(interface & native_interface)}/{len(native_interface)}, "
            f"contacts recovered={recovered}/{len(native_contacts)}, "
            f"IRMSD={irmsd:.9f}, score={score:.9f}"
        )

    ordered = sorted(
        rows, key=lambda row: (-row["Final Score"], row["Pose Rank (ZDOCK)"])
    )
    for final_rank, row in enumerate(ordered, start=1):
        row["Final Rank"] = final_rank

    destination = OUTPUT / "zdock_interface_scores.csv"
    with destination.open("w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS)
        writer.writeheader()
        writer.writerows(rows)

    with destination.open(newline="") as handle:
        reader = csv.DictReader(handle)
        saved = list(reader)
        assert reader.fieldnames == COLUMNS
    assert len(saved) == 10
    assert [int(row[COLUMNS[0]]) for row in saved] == list(range(1, 11))
    assert sorted(int(row["Final Rank"]) for row in saved) == list(range(1, 11))
    assert list(OUTPUT.glob("*.csv")) == [destination]
    print("Final ordering:", [row[COLUMNS[0]] for row in ordered])
    print(f"Verified CSV: {destination}")


if __name__ == "__main__":
    main()
