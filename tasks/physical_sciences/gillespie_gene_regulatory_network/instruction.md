The machine has 4 CPUs, 15 GB of memory and 20 GB of disk, and no network. `OMP_NUM_THREADS` and `OPENBLAS_NUM_THREADS` are 4; Python's `os.cpu_count()` reports the host's CPUs, so size worker pools by the 4.

You are implementing a NumPy-only stochastic simulation workflow for a
three-gene mutual-inhibition regulatory network. The full scientific
specification is in `/media/user/data/agenthle/physical_sciences/gillespie_gene_regulatory_network/base/input/problem_spec.md`.

## Your Task
1. Read `/media/user/data/agenthle/physical_sciences/gillespie_gene_regulatory_network/base/input/problem_spec.md` end to end. It defines:
   - Tier 1: exact Gillespie SSA for a birth-death process.
   - Tier 2: exact Gillespie SSA for a three-gene mutual-inhibition network.
   - Tier 3: bifurcation scan plus tau-leaping comparison.
   - Required JSON schemas, seeds, event counts, initial states, parameters, and runtime budget.

2. `python` (Python 3.12) has NumPy 2.4.4 installed, which is all the Task needs; use the
   standard library for JSON, time, and math utilities.

3. Implement the simulations from scratch in Python/NumPy:
   - Use `numpy.random.default_rng(seed)` for all random number generation.
   - Use exact SSA for Tier 1, Tier 2 and the Tier 3 bifurcation scan.
   - Implement tau-leaping for the Tier 3 comparison with the leap condition and
     non-negative population handling described in the spec.
   - Do not use SciPy, GillesPy2, BioSimulator, StochPy, COPASI, StochKit, or
     any dedicated stochastic simulation package.

4. Save all final artifacts under `/media/user/data/agenthle/physical_sciences/gillespie_gene_regulatory_network/base/output`:
   - `/media/user/data/agenthle/physical_sciences/gillespie_gene_regulatory_network/base/output/tier1_results.json`
   - `/media/user/data/agenthle/physical_sciences/gillespie_gene_regulatory_network/base/output/tier1_trace.json`
   - `/media/user/data/agenthle/physical_sciences/gillespie_gene_regulatory_network/base/output/tier2_results.json`
   - `/media/user/data/agenthle/physical_sciences/gillespie_gene_regulatory_network/base/output/tier2_trace.json`
   - `/media/user/data/agenthle/physical_sciences/gillespie_gene_regulatory_network/base/output/tier3_results.json`
   - `/media/user/data/agenthle/physical_sciences/gillespie_gene_regulatory_network/base/output/tier3_scan_trace.json`
   - `/media/user/data/agenthle/physical_sciences/gillespie_gene_regulatory_network/base/output/tier3_tau_trace.json`
   - `/media/user/data/agenthle/physical_sciences/gillespie_gene_regulatory_network/base/output/gillespie_solver.py`

   `gillespie_solver.py` must contain your reusable implementation and be runnable
   on its own with Python and NumPy. No other source files are collected. State
   how to invoke it if it needs arguments. Also expose `replay(request)` as
   specified in the input. Use the same numerical implementation for both
   entry points. Do not rely on cached results.

## Output Contract
- Follow the JSON schemas in `problem_spec.md` for all seven result files.
  Save the full Tier 1 trace and embed a run record for every Tier 2 and Tier 3
  trajectory, including the final steps and, for comparisons, wall times.
- Probabilities and basin fractions must be finite values in `[0, 1]` and should
  sum to one where the spec defines a partition.
- Use the exact Tier 3 alpha grid and comparison points from the spec.
- Whole-submission requirements: the three results files must be readable JSON
  objects. Tier 2 needs a `parameters` object and
  ten `trajectory_stats` rows. Tier 3 needs both sections, 30 scan rows, five
  comparison points and the ordered `alpha_values` grid within 1e-6 relative
  error at every entry. A failure here or a banned import gives zero overall.
  Use regular UTF-8 files of at most 20,000,000 bytes each and retain full
  numerical precision. Missing traces, missing run evidence, or unusable source
  cost the dependent credit only. Long-run experiment credit requires matching
  replays; acceleration is also timed independently. See the spec for limits.
- Overwrite stale files in `/media/user/data/agenthle/physical_sciences/gillespie_gene_regulatory_network/base/output` if they already exist.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
