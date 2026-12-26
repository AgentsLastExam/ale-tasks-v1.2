"""Reference solution: solves the three tiers of problem_spec.md with NumPy only, as an agent would.

- Tier 1: each player's minimax linear program solved exactly by enumerating its vertices (NumPy
  linear solves, no optimisation library).
- Tier 2: vanilla CFR, 10,000 iterations (kuhn_indep.py).
- Tier 3: tier3_solver.py, external-sampling MCCFR with averaging at the sampled opponent's
  information sets (standard library only), is written to output/ as the spec's replayable solver
  and run as the verifier runs it, 500,000 iterations (1,000,000 traversals) from seed 20261202,
  about 16 s on one CPU; its output is tier 3's average_strategy, unchanged.

kuhn_indep.py and leduc_indep.py are the Task audit's own implementations, written from the spec
without the v1.1 scorer. The reported exploitabilities and game value come from their best
responses, so the scorer's 0.001 agreement check compares two independent computations.
"""

import itertools
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kuhn_indep as K  # noqa: E402
import leduc_indep as L  # noqa: E402

OUTPUT_DIR = Path("/media/user/data/agenthle/computing_math/cfr_game_theory_equilibrium/base/output")
OUT = OUTPUT_DIR / "results.json"
SOLVER = OUTPUT_DIR / "tier3_solver.py"
TIER3_ITERATIONS, TIER3_SEED = 500_000, 20261202
A = np.array([[3, -2, 5, 1, -4],
              [-1, 4, -3, 2, 6],
              [7, -5, 0, -1, 3],
              [-6, 8, 2, 4, -2],
              [1, 3, -7, 5, 0]], dtype=float)
PARAMS = {"ranks": [1, 2, 3, 4], "n_suits": 2, "deck_size": 8, "bet_sizes": {"1": 3, "2": 6},
          "max_raises": 2, "ante": 1}


def maximin(M):
    """max over mixed x of min_j (x^T M)_j: the best vertex of the LP
    max v  s.t.  x^T M[:, j] >= v for every column j,  x >= 0,  sum(x) = 1."""
    n, m = M.shape
    # z = (x, v); every inequality row g satisfies g @ z >= 0
    G = np.vstack([np.hstack([M.T, -np.ones((m, 1))]), np.hstack([np.eye(n), np.zeros((n, 1))])])
    equality = np.r_[np.ones(n), 0.0]
    best = None
    for rows in itertools.combinations(range(len(G)), n):
        system = np.vstack([G[list(rows)], equality])
        if abs(np.linalg.det(system)) < 1e-9:
            continue
        z = np.linalg.solve(system, np.r_[np.zeros(n), 1.0])
        if np.all(G @ z >= -1e-12) and (best is None or z[-1] > best[-1] + 1e-12):
            best = z
    x = np.where(best[:n] > 1e-12, best[:n], 0.0)
    return x / x.sum(), float(best[-1])


def tier1():
    x, v = maximin(A)
    y, w = maximin(-A.T)
    value = float(x @ A @ y)
    assert abs(v + w) < 1e-9 and abs(value - v) < 1e-9, (v, w, value)
    assert (A @ y).max() <= value + 1e-9 and (x @ A).min() >= value - 1e-9
    return {"game_value": value, "row_strategy": x.tolist(), "col_strategy": y.tolist(),
            "row_support": [int(i) for i in np.flatnonzero(x > 0)],
            "col_support": [int(i) for i in np.flatnonzero(y > 0)]}


def tier2():
    shutil.copyfile(Path(__file__).resolve().parent / "kuhn_indep.py", OUTPUT_DIR / "tier2_solver.py")
    strategy = K.vanilla_cfr(10000)["average_strategy"]
    return {"n_iterations": 10000, "final_exploitability": float(K.expl(strategy)),
            "average_strategy": strategy, "game_value_estimate": float(K.ev(strategy)),
            "n_information_sets": len(strategy)}


def tier3(iterations=TIER3_ITERATIONS, seed=TIER3_SEED):
    """Deliver the solver, run it as the spec's contract says, and report its output."""
    shutil.copyfile(Path(__file__).resolve().parent / "tier3_solver.py", SOLVER)
    strategy_file = OUTPUT_DIR / "tier3_strategy.json"
    subprocess.run([sys.executable, str(SOLVER), "--iterations", str(iterations),
                    "--seed", str(seed), "--output", str(strategy_file)], check=True)
    strategy = json.loads(strategy_file.read_text())["average_strategy"]
    strategy_file.unlink()
    exploitability, br0, br1 = L.exploitability(strategy)
    print(f"tier3: ES-MCCFR {iterations} iterations, seed {seed}, BR0 {br0:.6f}, "
          f"BR1 (P0 terms) {br1:.6f}", flush=True)
    return {"n_iterations": iterations, "seed": seed, "final_exploitability": float(exploitability),
            "n_information_sets": len(strategy), "average_strategy": strategy,
            "game_params": PARAMS}


print(sys.executable, sys.version.split()[0], "NumPy", np.__version__, flush=True)
start = time.time()
results = {"tier1": tier1(), "tier2": tier2(), "tier3": tier3()}
OUT.write_text(json.dumps(results, indent=1) + "\n")
print(f"tier1 value {results['tier1']['game_value']:.12f} x {results['tier1']['row_strategy']} "
      f"y {results['tier1']['col_strategy']}")
print(f"tier2 exploitability {results['tier2']['final_exploitability']:.6f} "
      f"value {results['tier2']['game_value_estimate']:.6f}")
print(f"tier3 exploitability {results['tier3']['final_exploitability']:.6f} "
      f"({results['tier3']['n_information_sets']} information sets); {time.time() - start:.0f} s")
