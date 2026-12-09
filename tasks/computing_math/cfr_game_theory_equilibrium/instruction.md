You are working on a Linux machine.

## Your Task
Implement equilibrium solvers for three progressively harder two-player zero-sum games, save one combined `results.json`, and deliver the Tier 3 solver as a replayable `tier3_solver.py`.

## Visible Input
- Authoritative problem specification: `/media/user/data/agenthle/computing_math/cfr_game_theory_equilibrium/base/input/problem_spec.md`
- Solve-time runtime manifest: `/media/user/data/agenthle/computing_math/cfr_game_theory_equilibrium/base/input/runtime_env/pyproject.toml`
- Solve-time runtime lockfile: `/media/user/data/agenthle/computing_math/cfr_game_theory_equilibrium/base/input/runtime_env/uv.lock`

## Runtime
- `python3` (Python 3.12) already has the lockfile's NumPy 1.26.4 installed.

## What You Must Produce
Write `/media/user/data/agenthle/computing_math/cfr_game_theory_equilibrium/base/output/results.json` and `/media/user/data/agenthle/computing_math/cfr_game_theory_equilibrium/base/output/tier3_solver.py`.

The JSON must contain top-level keys `tier1`, `tier2`, and `tier3`:
- `tier1`: matrix-game equilibrium value, row/column mixed strategies, and row/column support indices
- `tier2`: Kuhn poker CFR iterations, final exploitability, average strategy, game value estimate, and information-set count
- `tier3`: 4-rank Leduc MCCFR iterations and seed, final exploitability, full average strategy map, information-set count, and exact game parameters

`tier3_solver.py` is the Tier 3 solver whose run produced `tier3`'s average strategy; the verifier runs it again, as the specification's "Replayable Solver" section describes.

## Rules
- Read `/media/user/data/agenthle/computing_math/cfr_game_theory_equilibrium/base/input/problem_spec.md` first and follow it closely.
- Do not modify any files under `/media/user/data/agenthle/computing_math/cfr_game_theory_equilibrium/base/input`.
- Do not write outside `/media/user/data/agenthle/computing_math/cfr_game_theory_equilibrium/base/output`.
- Use only the staged local inputs and the software already available on this machine.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
