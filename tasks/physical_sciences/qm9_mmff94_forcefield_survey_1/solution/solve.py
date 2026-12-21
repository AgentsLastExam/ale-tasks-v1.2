"""Reference solution: the five-phase survey run live from the archive, as survey_protocol.json fixes it.

usage: solve.py [--workers N] [--out DIR] [--work DIR]
Phases 1 and 2 take about 30 minutes on 4 CPUs; Phases 3 to 5 under a minute.
"""
import argparse
import csv
import json
import math
import os
import sys
import tarfile
import time
from multiprocessing import Pool
from pathlib import Path

import matplotlib
import numpy as np
from rdkit import Chem, RDLogger
from rdkit.Chem import AllChem
from rdkit.Chem.Scaffolds import MurckoScaffold
from rdkit.Geometry import Point3D

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

RDLogger.DisableLog("rdApp.*")
BASE = Path("/media/user/data/agenthle/physical_sciences/qm9_mmff94_forcefield_survey_1/base")
HETERO = ("N", "O", "F")
# Covalent radii (angstrom) for the bond graph of a QM9 geometry.
RADIUS = {"H": 0.31, "C": 0.76, "N": 0.71, "O": 0.66, "F": 0.57}


def read_xyz(text):
    """QM9 XYZ: atom count, 'gdb <id> ...', atoms, frequencies, 'SMILES_GDB<TAB>SMILES_relaxed', InChIs."""
    lines = text.splitlines()
    n = int(lines[0])
    mol_id = int(lines[1].split()[1])
    atoms = []
    for line in lines[2:2 + n]:
        sym, x, y, z = line.replace("*^", "e").split()[:4]
        atoms.append((sym, (float(x), float(y), float(z))))
    smiles = lines[n + 3].split()[1]
    return mol_id, atoms, smiles


def hetero_indices(mol):
    return [a.GetIdx() for a in mol.GetAtoms() if a.GetSymbol() in HETERO]


def pair_distance(positions, pair):
    return float(math.dist(positions[pair[0]], positions[pair[1]]))


# ---------------------------------------------------------------- Phase 1
def phase1_one(item):
    mol_id, smiles, qm9_dist = item
    mol = Chem.MolFromSmiles(smiles)
    if mol is None:
        return mol_id, smiles, qm9_dist, None, "smiles_parse_failed"
    mol = Chem.AddHs(mol)
    if not AllChem.MMFFHasAllMoleculeParams(mol):
        return mol_id, smiles, qm9_dist, None, "mmff_parameters_missing"
    params = AllChem.ETKDG()
    params.randomSeed = 42
    params.numThreads = 1
    if AllChem.EmbedMolecule(mol, params) == -1:
        return mol_id, smiles, qm9_dist, None, "embedding_failed"
    AllChem.MMFFOptimizeMolecule(mol, mmffVariant="MMFF94", maxIters=200)
    pair = hetero_indices(mol)
    if len(pair) != 2:
        return mol_id, smiles, qm9_dist, None, f"{len(pair)}_heteroatoms_after_addhs"
    return mol_id, smiles, qm9_dist, pair_distance(mol.GetConformer().GetPositions(), pair), None


# ---------------------------------------------------------------- Phase 2
def phase2_one(row):
    mol = Chem.AddHs(Chem.MolFromSmiles(row["smiles"]))
    params = AllChem.ETKDGv3()
    params.randomSeed = 42
    params.numThreads = 1
    params.pruneRmsThresh = -1
    conf_ids = list(AllChem.EmbedMultipleConfs(mol, 200, params))
    results = AllChem.MMFFOptimizeMoleculeConfs(mol, numThreads=1, maxIters=200, mmffVariant="MMFF94")
    best = None
    for k, (_, energy) in enumerate(results):
        if best is None or energy < results[best][1]:  # strict: ties keep the earlier conformer
            best = k
    positions = mol.GetConformer(conf_ids[best]).GetPositions()
    pair = hetero_indices(mol)
    return dict(row, n_confs=len(conf_ids), gm_dist=pair_distance(positions, pair),
                gm_energy=float(results[best][1]), gm_positions=positions.tolist())


# ---------------------------------------------------------------- Phase 4
def fresh_energy(mol):
    props = AllChem.MMFFGetMoleculeProperties(mol, mmffVariant="MMFF94")
    return AllChem.MMFFGetMoleculeForceField(mol, props).CalcEnergy()


def constrained_point(template, positions, pair, target):
    mol = Chem.Mol(template)
    conf = mol.GetConformer()
    for idx, xyz in enumerate(positions):
        conf.SetAtomPosition(idx, Point3D(*xyz))
    props = AllChem.MMFFGetMoleculeProperties(mol, mmffVariant="MMFF94")
    ff = AllChem.MMFFGetMoleculeForceField(mol, props)
    ff.MMFFAddDistanceConstraint(pair[0], pair[1], False, target, target, 10000.0)
    ff.Initialize()
    status = ff.Minimize(maxIts=1000, energyTol=1e-6, forceTol=1e-4)
    flat = ff.Positions()
    for idx in range(mol.GetNumAtoms()):
        conf.SetAtomPosition(idx, Point3D(flat[3 * idx], flat[3 * idx + 1], flat[3 * idx + 2]))
    return float(fresh_energy(mol)), int(status)


# ---------------------------------------------------------------- QM9-geometry relaxation
def bond_graph(atoms):
    edges = set()
    for a in range(len(atoms)):
        for b in range(a + 1, len(atoms)):
            limit = 1.2 * (RADIUS[atoms[a][0]] + RADIUS[atoms[b][0]])
            if math.dist(atoms[a][1], atoms[b][1]) < limit:
                edges.add((a, b))
    return edges


def graph_isomorphism(sym_a, adj_a, sym_b, adj_b):
    """Backtracking map a -> b preserving element and adjacency (both graphs have the same size)."""
    n = len(sym_a)
    order = sorted(range(n), key=lambda v: -len(adj_a[v]))
    # breadth-first order from the highest-degree atom keeps the search constrained
    seen, queue = [order[0]], [order[0]]
    while queue:
        v = queue.pop(0)
        for w in sorted(adj_a[v], key=lambda w: -len(adj_a[w])):
            if w not in seen:
                seen.append(w)
                queue.append(w)
    seen += [v for v in order if v not in seen]
    mapping, used = {}, set()

    def extend(k):
        if k == n:
            return True
        v = seen[k]
        for w in range(n):
            if w in used or sym_b[w] != sym_a[v] or len(adj_b[w]) != len(adj_a[v]):
                continue
            if any((u in mapping) and (mapping[u] not in adj_b[w]) for u in adj_a[v]):
                continue
            mapping[v] = w
            used.add(w)
            if extend(k + 1):
                return True
            del mapping[v]
            used.discard(w)
        return False

    return mapping if extend(0) else None


def relax_qm9(xyz_text, smiles, gm_energy, qm9_dist):
    _, atoms, _ = read_xyz(xyz_text)
    mol = Chem.AddHs(Chem.MolFromSmiles(smiles))
    sym_x = [s for s, _ in atoms]
    adj_x = [set() for _ in atoms]
    for a, b in bond_graph(atoms):
        adj_x[a].add(b)
        adj_x[b].add(a)
    sym_m = [a.GetSymbol() for a in mol.GetAtoms()]
    adj_m = [set(n.GetIdx() for n in a.GetNeighbors()) for a in mol.GetAtoms()]
    if len(sym_x) != len(sym_m):
        raise RuntimeError("atom count differs between the XYZ and the SMILES")
    mapping = graph_isomorphism(sym_x, adj_x, sym_m, adj_m)
    if mapping is None:
        raise RuntimeError("no bond-graph isomorphism between the XYZ and the SMILES")
    conf = Chem.Conformer(mol.GetNumAtoms())
    for x_idx, m_idx in mapping.items():
        conf.SetAtomPosition(m_idx, Point3D(*atoms[x_idx][1]))
    mol.AddConformer(conf, assignId=True)
    pair = hetero_indices(mol)
    start = pair_distance(mol.GetConformer().GetPositions(), pair)
    if abs(start - qm9_dist) > 1e-9:
        raise RuntimeError("mapped heteroatoms do not reproduce the QM9 distance")
    status = AllChem.MMFFOptimizeMolecule(mol, mmffVariant="MMFF94", maxIters=10000)
    if status != 0:
        raise RuntimeError(f"MMFF94 minimization did not converge (status {status})")
    dist = pair_distance(mol.GetConformer().GetPositions(), pair)
    energy = float(fresh_energy(mol))
    return dict(qm9_relaxed_heteroatom_distance=dist, qm9_relaxed_energy_above_global_min=energy - gm_energy,
                qm9_relaxed_energy=energy,
                failure_mode="conformer_preference" if abs(dist - qm9_dist) < 0.5 else "force_field_distortion")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--out", type=Path, default=BASE / "output")
    ap.add_argument("--work", type=Path, default=Path.home() / "qm9_solution_work")
    args = ap.parse_args()
    out, work = args.out, args.work
    out.mkdir(parents=True, exist_ok=True)
    work.mkdir(parents=True, exist_ok=True)
    protocol = json.loads((BASE / "input/survey_protocol.json").read_text())
    excluded = set(json.loads((BASE / "input/uncharacterized_ids.json").read_text()))
    print("OMP_NUM_THREADS", os.environ.get("OMP_NUM_THREADS"), "workers", args.workers, flush=True)

    # ---- Phase 1: stream the archive, keep molecules with exactly two N/O/F atoms
    t0 = time.time()
    archive_entries = retained = 0
    items, xyz_text = [], {}
    with tarfile.open(BASE / "input/dsgdb9nsd.xyz.tar.bz2", "r:bz2") as tf:
        for member in tf:
            if not member.isfile():
                continue
            archive_entries += 1
            text = tf.extractfile(member).read().decode()
            mol_id, atoms, smiles = read_xyz(text)
            if mol_id in excluded:
                continue
            retained += 1
            het = [xyz for sym, xyz in atoms if sym in HETERO]
            if len(het) == 2:
                items.append((mol_id, smiles, float(math.dist(het[0], het[1]))))
                xyz_text[mol_id] = text
    items.sort()
    print(f"archive {archive_entries} retained {retained} two-heteroatom {len(items)} ({time.time() - t0:.0f} s)",
          flush=True)
    candidates, skipped = [], []
    with open(out / "force_field_failures.csv", "w", newline="") as fh, \
            open(out / "phase1_skipped.csv", "w", newline="") as fs, Pool(args.workers) as pool:
        writer, skip_writer = csv.writer(fh), csv.writer(fs)
        writer.writerow(["Molecule_ID", "SMILES", "QM9_Dist_A", "RDKit_Dist_A", "Discrepancy_A"])
        skip_writer.writerow(["Molecule_ID", "SMILES", "reason"])
        for mol_id, smiles, qm9_dist, rd_dist, reason in pool.imap(phase1_one, items, chunksize=32):
            if reason:
                skipped.append(mol_id)
                skip_writer.writerow([mol_id, smiles, reason])
                continue
            if abs(rd_dist - qm9_dist) >= 1.0:
                disc = abs(rd_dist - qm9_dist)
                candidates.append(dict(id=mol_id, smiles=smiles, qm9_dist=qm9_dist, naive_dist=rd_dist,
                                       naive_disc=disc))
                writer.writerow([mol_id, smiles, repr(qm9_dist), repr(rd_dist), repr(disc)])
                fh.flush()
    print(f"phase1: {len(candidates)} candidates, {len(skipped)} skipped ({time.time() - t0:.0f} s)", flush=True)

    # ---- Phase 2: 200-conformer ETKDGv3 search per candidate
    t0 = time.time()
    with Pool(args.workers) as pool:
        p2 = list(pool.imap(phase2_one, candidates, chunksize=1))
    columns = ["Molecule_ID", "SMILES", "QM9_Dist_A", "Naive_MMFF94_Dist_A", "Naive_Discrepancy_A",
               "Global_Min_Dist_A", "Global_Min_Energy_kcal", "Residual_Discrepancy_A", "Classification"]
    with open(out / "phase2_classified.csv", "w", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(columns)
        for r in p2:
            r["residual"] = abs(r["gm_dist"] - r["qm9_dist"])
            r["class"] = "genuine_ff_failure" if r["residual"] >= 0.5 else "sampling_artifact"
            writer.writerow([r["id"], r["smiles"], repr(r["qm9_dist"]), repr(r["naive_dist"]), repr(r["naive_disc"]),
                             repr(r["gm_dist"]), repr(r["gm_energy"]), repr(r["residual"]), r["class"]])
    genuine = sorted((r for r in p2 if r["class"] == "genuine_ff_failure"), key=lambda r: (-r["residual"], r["id"]))
    n_artifacts = len(p2) - len(genuine)
    print(f"phase2: {len(genuine)} genuine, {n_artifacts} artifacts, "
          f"{sum(r['n_confs'] < 200 for r in p2)} with fewer than 200 conformers ({time.time() - t0:.0f} s)", flush=True)

    # ---- Phase 3: scaffolds and functional groups of the genuine failures
    smarts = {name: Chem.MolFromSmarts(s) for name, s in protocol["phase3"]["functional_group_smarts"].items()}

    def stats(values):
        return dict(count=len(values), mean_discrepancy=float(np.mean(values)),
                    max_discrepancy=float(max(values)), min_discrepancy=float(min(values)))

    by_scaffold, by_group, entries = {}, {}, []
    for rank, r in enumerate(genuine, 1):
        mol = Chem.MolFromSmiles(r["smiles"])
        scaffold = MurckoScaffold.MurckoScaffoldSmiles(mol=mol, includeChirality=True) or "acyclic"
        groups = sorted(name for name, q in smarts.items() if mol.HasSubstructMatch(q))
        by_scaffold.setdefault(scaffold, []).append(r["residual"])
        for g in groups:
            by_group.setdefault(g, []).append(r["residual"])
        entries.append(dict(rank=rank, smiles=r["smiles"], residual_discrepancy=r["residual"], scaffold=scaffold,
                            functional_groups=groups, qm9_dist=r["qm9_dist"], global_min_dist=r["gm_dist"]))
    scaffold_stats = {k: stats(v) for k, v in by_scaffold.items()}
    group_stats = {k: stats(v) for k, v in by_group.items()}
    scaffold_rank = sorted(scaffold_stats, key=lambda k: (-scaffold_stats[k]["mean_discrepancy"], k))
    group_rank = sorted(group_stats, key=lambda k: (-group_stats[k]["mean_discrepancy"], k))
    phase3 = dict(
        survey_statistics=dict(total_phase2_candidates=len(p2), genuine_ff_failures=len(genuine),
                               sampling_artifacts=n_artifacts, artifact_fraction=n_artifacts / len(p2)),
        scaffold_analysis=dict(most_affected_scaffold=scaffold_rank[0],
                               scaffold_stats_by_mean_discrepancy={k: scaffold_stats[k] for k in scaffold_rank},
                               functional_group_stats={k: group_stats[k] for k in group_rank}),
        top5_worst_molecules=entries[:5], all_genuine_failures=entries)
    (out / "phase3_scaffold_analysis.json").write_text(json.dumps(phase3, indent=1))

    # ---- Phase 4: constrained scans of the five worst, each point started from the Phase 2 minimum
    grid = [8.0 - 0.1 * k for k in range(56)]
    phase4, summary, characterization = {}, [], []
    for rank, r in enumerate(genuine[:5], 1):
        template = Chem.AddHs(Chem.MolFromSmiles(r["smiles"]))
        template.AddConformer(Chem.Conformer(template.GetNumAtoms()), assignId=True)
        pair = hetero_indices(template)
        scan = [constrained_point(template, r["gm_positions"], pair, d) for d in grid]
        energies = [e for e, _ in scan]
        forced, _ = constrained_point(template, r["gm_positions"], pair, r["qm9_dist"])
        curvature = {k: (energies[k - 1] - 2 * energies[k] + energies[k + 1]) / 0.01 for k in range(1, 55)}
        snap = max(range(1, 55), key=lambda k: (abs(curvature[k]), -k))
        data = dict(rank=rank, molecule_id=r["id"],
                    canonical_isomeric_smiles=Chem.MolToSmiles(Chem.MolFromSmiles(r["smiles"])),
                    heteroatom_pair="-".join(template.GetAtomWithIdx(i).GetSymbol() for i in pair),
                    qm9_heteroatom_distance=r["qm9_dist"], mmff94_global_min_distance=r["gm_dist"],
                    mmff94_global_min_energy=r["gm_energy"], quantum_forced_energy=forced,
                    conformational_snap_distance=grid[snap], snap_energy_drop=energies[snap - 1] - energies[snap + 1],
                    delta_e=forced - r["gm_energy"])
        phase4[f"rank_{rank}"] = dict(data=data, scan_distances=grid, scan_energies=energies,
                                      optimizer_status=[s for _, s in scan])
        summary.append({k: data[k] for k in ("rank", "molecule_id", "heteroatom_pair", "qm9_heteroatom_distance",
                                             "mmff94_global_min_distance", "mmff94_global_min_energy",
                                             "quantum_forced_energy", "conformational_snap_distance",
                                             "snap_energy_drop", "delta_e")})
        fig, ax = plt.subplots(figsize=(8, 5))
        ax.plot(grid, energies, "o-", markersize=3, label="constrained MMFF94 scan")
        ax.axvline(r["qm9_dist"], color="tab:red", linestyle="--", label=f"QM9 distance {r['qm9_dist']:.3f} Å")
        ax.set_xlabel(f"{data['heteroatom_pair']} distance (Å)")
        ax.set_ylabel("MMFF94 energy without restraint (kcal/mol)")
        ax.set_title(f"Rank {rank}: QM9 {r['id']} {r['smiles']}")
        ax.legend()
        fig.tight_layout()
        fig.savefig(out / f"pes_scan_rank{rank}.png", dpi=100)
        plt.close(fig)
        relaxed = relax_qm9(xyz_text[r["id"]], r["smiles"], r["gm_energy"], r["qm9_dist"])
        characterization.append(dict(rank=rank, molecule_id=r["id"], **relaxed))
        print(f"rank {rank} {r['id']} {r['smiles']}: {relaxed}", flush=True)
    (out / "phase4_pes_results.json").write_text(json.dumps(phase4, indent=1))

    # ---- Phase 5
    n_pref = sum(c["failure_mode"] == "conformer_preference" for c in characterization)
    numbers = "; ".join(
        f"rank {entry['rank']}: shift {entry['qm9_relaxed_heteroatom_distance'] - row['qm9_dist']:+.4f} Å, "
        f"gap {entry['qm9_relaxed_energy_above_global_min']:+.4f} kcal/mol"
        for entry, row in zip(characterization, genuine[:5]))
    text = (f"On relaxation {n_pref} of five retain the QM9 separation to <0.5 Å despite the large "
            f"discrepancy of the best sampled structure (conformer preference); {5 - n_pref} show "
            f"distortion on this coordinate. Relaxed minus QM9 distance and relaxed minus sampled energy: "
            f"{numbers}. Positive gaps favor the sampled structure under MMFF94, weakly for near-zero "
            "gaps; negative gaps would favor the relaxed QM9 start. Retention of one separation does not "
            "establish stationarity of the input or preservation of other coordinates. The finite search "
            "does not establish global optimality or quantum energy ordering. Rates are conditional on "
            f"the screen ({len(skipped)} numerical skips); the leading scaffold mean rests on "
            f"{scaffold_stats[scaffold_rank[0]]['count']} observation(s), not evidence of systematic bias alone.")
    phase5 = dict(
        survey_statistics=dict(total_molecules_scanned=retained, phase1_candidates=len(candidates),
                               genuine_ff_failures=len(genuine), sampling_artifacts=n_artifacts,
                               artifact_fraction=n_artifacts / len(p2)),
        scaffold_analysis=dict(most_affected_scaffold=scaffold_rank[0], top_functional_groups=group_rank[:5]),
        top5_characterization=dict(molecules=[{k: c[k] for k in (
            "rank", "molecule_id", "qm9_relaxed_heteroatom_distance", "qm9_relaxed_energy_above_global_min",
            "failure_mode")} for c in characterization], failure_mode_distinction=text),
        top5_pes_summary=summary)
    (out / "phase5_final_report.json").write_text(json.dumps(phase5, indent=1))
    print(json.dumps(phase5["survey_statistics"]), flush=True)


if __name__ == "__main__":
    sys.exit(main())
