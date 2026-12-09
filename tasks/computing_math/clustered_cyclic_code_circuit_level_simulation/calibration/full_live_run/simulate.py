"""Clustered-cyclic Z-memory experiment, written from the instruction alone (the audit's implementation).

Builds the QUITS v1.0.0 cardinal circuits with the E, N, S, W DSATUR schedule, samples them
with Stim and decodes the full undecomposed DEM (one column per flattened error instruction)
with the supplied FastBpOsd (min-sum 0.625, 200 iterations, OSD-CS order 5).

usage:
  simulate.py circuits OUTDIR
  simulate.py run RECEIPTS --workers N [--base-seed S] [--batch B] [--batches K]
  simulate.py table RECEIPTS OUTPUT_DIR

`run` samples row r with seed S + r in batches of B shots (K batches, default all 5,000 shots)
and writes one receipt per row; `table` writes the CSV and simulation_manifest.json from them.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path

import networkx as nx
import numpy as np
import stim
from scipy.sparse import csc_matrix
from quits import CircuitBuildOptions, ErrorModel
from quits.qldpc_code import QlpPolyCode
from quits.qldpc_code.circuit_construction.cardinal import CardinalBuilder

HERE = Path(__file__).resolve().parent
INPUT = Path("/media/user/data/agenthle/computing_math/clustered_cyclic_code_circuit_level_simulation/base/input")
GRID = INPUT / "simulation_grid.csv"
sys.path.insert(0, str(HERE))
from fd_wrapper import FastBpOsd  # noqa: E402

# Seed matrices from cc_codes_quits_extraction.tex as exponent lists, and the lift p.
CODE_SEEDS = {
    "[24,8,3]": ([[[0, 2], [1, 2]], [[0, 1], [1, 2]]], [[[0, 2], [1, 2]], [[0, 1], [0, 1]]], 3),
    "[40,8,5]": ([[[1, 3], [1, 4]], [[1, 4], [1, 4]]], [[[0, 1], [3, 4]], [[0, 4], [0, 4]]], 5),
    "[56,8,7]": ([[[1, 5], [1, 3]], [[0, 2], [0, 3]]], [[[2, 5], [0, 1]], [[5, 6], [4, 6]]], 7),
}
HEADER = ["code", "n", "k", "d", "p_physical", "num_rounds", "num_shots", "num_failures",
          "p_logical", "lfr_per_round", "lfr_per_round_per_qubit"]


def color_edges_dsatur(builder: CardinalBuilder) -> None:
    """Per direction E, N, S, W: DSATUR on the CNOT conflict graph in QUITS's edge-list order."""
    code = builder.code
    for direction in ("E", "N", "S", "W"):
        edges = getattr(code, f"edges_{direction}")
        graph = nx.Graph()
        graph.add_nodes_from(range(len(edges)))
        for i in range(len(edges)):
            for j in range(i + 1, len(edges)):
                if set(edges[i]) & set(edges[j]):
                    graph.add_edge(i, j)
        colors = nx.coloring.greedy_color(graph, strategy="DSATUR")
        grouped = {}
        for index, edge in enumerate(edges):
            grouped.setdefault(colors[index], []).append(edge)
        setattr(code, f"colored_edges_{direction}", {c: grouped[c] for c in sorted(grouped)})
        code.num_colors[direction] = len(grouped)
    code.depth = sum(code.num_colors.values())


CardinalBuilder.color_edges = color_edges_dsatur


def grid_rows():
    return list(csv.DictReader(GRID.open(newline="")))


def build(row) -> stim.Circuit:
    first, second, lift = CODE_SEEDS[row["code"]]
    p = float(row["p_physical"])
    return QlpPolyCode(first, second, lift).build_circuit(
        strategy="cardinal", error_model=ErrorModel(p, p, p, p),
        num_rounds=int(row["num_rounds"]), basis="Z",
        circuit_build_options=CircuitBuildOptions(), seed=1,
    )


def full_dem_matrices(model: stim.DetectorErrorModel):
    drows, dcols, orows, ocols, priors = [], [], [], [], []
    for instruction in model.flattened():
        if instruction.type != "error":
            continue
        column = len(priors)
        priors.append(instruction.args_copy()[0])
        dets, obs = set(), set()
        for target in instruction.targets_copy():
            if target.is_relative_detector_id():
                dets ^= {target.val}
            elif target.is_logical_observable_id():
                obs ^= {target.val}
        drows += sorted(dets)
        dcols += [column] * len(dets)
        orows += sorted(obs)
        ocols += [column] * len(obs)
    check = csc_matrix((np.ones(len(drows), np.uint8), (drows, dcols)), shape=(model.num_detectors, len(priors)))
    logical = csc_matrix((np.ones(len(orows), np.uint8), (orows, ocols)), shape=(model.num_observables, len(priors)))
    return check, logical, np.asarray(priors, np.float64)


def run_row(args):
    index, row, seed, batch, max_batches, outdir = args
    started = time.monotonic()
    circuit = build(row)
    check, logical, priors = full_dem_matrices(circuit.detector_error_model(decompose_errors=False))
    decoder = FastBpOsd(check, priors, ms_scaling_factor=0.625, max_iter=200, osd_order=5)
    sampler = circuit.compile_detector_sampler(seed=seed)
    batches = []  # per batch: [shots, failures]
    remaining = int(row["num_shots"])
    while remaining and len(batches) < max_batches:
        n = min(batch, remaining)
        dets, actual = sampler.sample(n, separate_observables=True)
        corrections = np.asarray([decoder.decode(s.astype(np.uint8))[0] for s in dets], np.uint8)
        predicted = np.asarray(logical @ corrections.T).T % 2
        batches.append([n, int(np.any(predicted != actual, axis=1).sum())])
        remaining -= n
    receipt = {"row": index, "seed": seed, "batch": batch, "columns": len(priors), "batches": batches,
               "shots": sum(b[0] for b in batches), "num_failures": sum(b[1] for b in batches),
               "seconds": time.monotonic() - started}
    Path(outdir, f"row_{index:03}.json").write_text(json.dumps(receipt))
    return receipt


def rates(failures, shots, rounds, k):
    p = failures / shots
    if p >= 1:
        return p, 1.0, 1.0
    return p, -math.expm1(math.log1p(-p) / rounds), -math.expm1(math.log1p(-p) / (rounds * k))


def write_outputs(outdir: Path, rows, failures, seeds):
    with open(outdir / "logical_error_rates_3codes.csv", "w", newline="") as handle:
        w = csv.writer(handle, lineterminator="\n")
        w.writerow(HEADER)
        for row, f in zip(rows, failures):
            p, l1, l2 = rates(f, int(row["num_shots"]), int(row["num_rounds"]), int(row["k"]))
            w.writerow([row["code"], row["n"], row["k"], row["d"], row["p_physical"], row["num_rounds"],
                        row["num_shots"], f, repr(p), repr(l1), repr(l2)])
    (outdir / "simulation_manifest.json").write_text(json.dumps({"sampling_seeds": seeds}, indent=1))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=["circuits", "run", "table"])
    ap.add_argument("dirs", nargs="+")
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--base-seed", type=int, default=7_340_000_000_000)
    ap.add_argument("--batch", type=int, default=250)
    ap.add_argument("--batches", type=int, default=10**9)
    a = ap.parse_args()
    rows = grid_rows()
    if a.mode == "circuits":
        out = Path(a.dirs[0])
        out.mkdir(parents=True, exist_ok=True)
        for i, row in enumerate(rows):
            (out / f"row_{i:03}.stim").write_text(str(build(row)))
        return
    receipts = Path(a.dirs[0])
    if a.mode == "table":
        done = [json.loads((receipts / f"row_{i:03}.json").read_text()) for i in range(len(rows))]
        assert all(r["shots"] == int(row["num_shots"]) for r, row in zip(done, rows))
        write_outputs(Path(a.dirs[1]), rows, [r["num_failures"] for r in done], [r["seed"] for r in done])
        return
    receipts.mkdir(parents=True, exist_ok=True)
    # the slow rows first: larger codes, then the low-p (42-round) rows
    order = sorted(range(len(rows)), key=lambda i: (-int(rows[i]["n"]), float(rows[i]["p_physical"]) >= 0.005, i))
    with ProcessPoolExecutor(max_workers=a.workers) as pool:
        futures = [pool.submit(run_row, (i, rows[i], a.base_seed + i, a.batch, a.batches, str(receipts))) for i in order]
        for future in as_completed(futures):
            r = future.result()
            print(json.dumps({"row": r["row"], "failures": r["num_failures"], "seconds": round(r["seconds"], 1)}), flush=True)


if __name__ == "__main__":
    main()
