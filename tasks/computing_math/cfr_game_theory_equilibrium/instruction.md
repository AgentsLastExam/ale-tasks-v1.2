You are working on a Linux machine.

## Your Task
Implement equilibrium solvers for three progressively harder two-player zero-sum games. Deliver one combined results file and both replayable poker solvers.

## Visible Input
- Authoritative problem specification: `/media/user/data/agenthle/computing_math/cfr_game_theory_equilibrium/base/input/problem_spec.md`
- Solve-time runtime manifest: `/media/user/data/agenthle/computing_math/cfr_game_theory_equilibrium/base/input/runtime_env/pyproject.toml`
- Solve-time runtime lockfile: `/media/user/data/agenthle/computing_math/cfr_game_theory_equilibrium/base/input/runtime_env/uv.lock`

## Runtime
- `python3` (Python 3.12) already has the lockfile's NumPy 1.26.4 installed.

## What You Must Produce
Write `results.json`, `tier2_solver.py` and `tier3_solver.py` under `/media/user/data/agenthle/computing_math/cfr_game_theory_equilibrium/base/output`.

The JSON must contain top-level keys `tier1`, `tier2`, and `tier3`:
- `tier1`: matrix-game equilibrium value, row/column mixed strategies, and row/column support indices
- `tier2`: Kuhn poker vanilla CFR iterations (1–10,000 for the submitted average), final exploitability, average strategy, game value estimate, and information-set count
- `tier3`: 4-rank Leduc MCCFR iterations and seed, final exploitability, full average strategy map, information-set count, and exact game parameters

Deliver the actual vanilla CFR (Kuhn) and external-sampling MCCFR (Leduc) implementations that produced the submitted averages. Each solver writes its average, regrets and cumulative strategy weights when replayed. An Orbit model judge inspects the source alongside measurements at short and declared counts. See each tier's replay contract in the specification. Each replay has one CPU, a 4 GiB address-space limit and 600 seconds.

## Scoring
Credit is for consecutive passing tiers starting at Tier 1: **0** if Tier 1 fails, **0.33** if Tier 1 passes but Tier 2 fails, **0.67** if Tiers 1 and 2 pass but Tier 3 fails, and **1** if all three pass. Passing a later tier cannot make up for an earlier failure. Smaller exploitability and faster replays do not earn extra points.

## Rules
- Read `/media/user/data/agenthle/computing_math/cfr_game_theory_equilibrium/base/input/problem_spec.md` first and follow it closely.
- Do not modify any files under `/media/user/data/agenthle/computing_math/cfr_game_theory_equilibrium/base/input`.
- Do not write outside `/media/user/data/agenthle/computing_math/cfr_game_theory_equilibrium/base/output`.
- Use only the staged local inputs and the software already available on this machine.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
