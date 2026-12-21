The machine has 4 CPUs, 15 GB of memory and 10 GB of disk, and no network. `OMP_NUM_THREADS` is 4; Python's `os.cpu_count()` reports the host's CPUs, so size worker pools by the 4.

You are surveying systematic failures of the MMFF94 molecular-mechanics force field
relative to B3LYP/6-31G(2df,p) reference geometries across the QM9 dataset.

## Variant
`base`: Five-phase MMFF94 vs QM9 force-field failure survey on the full QM9 dataset.

## Input
- QM9 archive (bz2-compressed tar of 133,885 XYZ files): `/media/user/data/agenthle/physical_sciences/qm9_mmff94_forcefield_survey_1/base/input/dsgdb9nsd.xyz.tar.bz2`
- Exclude the 3,054 molecule IDs in `/media/user/data/agenthle/physical_sciences/qm9_mmff94_forcefield_survey_1/base/input/uncharacterized_ids.json`,
  the QM9 authors' published geometry-consistency exclusions. The retained
  survey population is 130,831 molecules, including molecules skipped by the
  numerical protocol below. Do not select an arbitrary subset of the archive.
- Read `/media/user/data/agenthle/physical_sciences/qm9_mmff94_forcefield_survey_1/base/input/survey_protocol.json` for the exact numerical settings,
  functional-group definitions, aggregation rules, and output field conventions.
- Stream the archive with `tarfile.open(..., "r:bz2")`. Do not extract it on disk.

## Software
- Python 3.12 is on PATH (`python`) with RDKit 2026.03.1, NumPy, pandas,
  matplotlib and psutil installed. Use RDKit 2026.03.1, NumPy, pandas, and matplotlib.
- All dataset inputs are provided locally.

## Output Directory
Write every result file directly inside:

```
/media/user/data/agenthle/physical_sciences/qm9_mmff94_forcefield_survey_1/base/output
```

## What You Must Produce

Deliver the ten primary files below and the auxiliary skip log in the output directory.
**Completeness gate:** the entire score is zero if any primary file is missing
or is not a regular file, a CSV or JSON cannot be read as UTF-8 or parsed,
a nonempty Phase 2 CSV lacks `Classification`, Phase 4 lacks any of the five
rank objects with parseable SMILES, or Phase 5 lacks any of its four top-level keys.
The auxiliary log is collected for audit, not part of this gate. After the gate,
the five phases contribute 10%, 25%, 25%, 30% and 10% respectively. Assessment
includes cohort-wide accuracy, consistency across files, the plotted results
and the scientific interpretation. Use full precision or at least six decimal
places for numerical output; apply thresholds and rankings before rounding.

1. `force_field_failures.csv` — Phase 1. For every QM9 molecule with exactly
   2 heteroatoms (O/N/F): embed one ETKDG conformer with `randomSeed=42`,
   MMFF94-optimize, measure the heteroatom–heteroatom distance, and compare
   to the QM9 B3LYP distance. Emit rows with `|Discrepancy_A| >= 1.0` using
   columns `Molecule_ID, SMILES, QM9_Dist_A, RDKit_Dist_A, Discrepancy_A`.
   Flush continuously so a crash late in the scan does not lose earlier rows.
   Use the second SMILES field (relaxed geometry), without canonicalizing or
   reordering atoms before embedding. Use `AllChem.ETKDG()` (v1), one thread,
   and `MMFFOptimizeMolecule(mmffVariant='MMFF94', maxIters=200)`.
   `Discrepancy_A` is the absolute distance difference: include both directions.
   Skip a molecule if SMILES parsing, MMFF parameterization, or the standard
   embedding call fails; record one row per skipped eligible molecule in
   `phase1_skipped.csv` with columns `Molecule_ID, reason` (extra columns allowed).
   Do not use alternative embeddings or unbounded retries. Retain the geometry
   after 200 optimization iterations even if the convergence status is 1.
2. `phase2_classified.csv` — Phase 2. For every Phase 1 row, run a 200-conformer
   ETKDGv3 search (`randomSeed=42`), MMFF94-optimize each conformer, pick the
   lowest-energy conformer, and measure its heteroatom distance. Classify
   `genuine_ff_failure` when the residual discrepancy (|global-min dist − QM9 dist|)
   >= 0.5 Å, otherwise `sampling_artifact`. Columns: `Molecule_ID, SMILES,
   QM9_Dist_A, Naive_MMFF94_Dist_A, Naive_Discrepancy_A, Global_Min_Dist_A,
   Global_Min_Energy_kcal, Residual_Discrepancy_A, Classification`.
   Use one thread, `pruneRmsThresh=-1`, all other ETKDGv3 defaults, and
   `MMFFOptimizeMoleculeConfs(numThreads=1, mmffVariant='MMFF94', maxIters=200)`.
   Use the original second SMILES for this embedding too, even if you report
   equivalent canonical SMILES. Both CSVs must contain one row per candidate,
   joined by ID, not row position. Request 200 conformers; select the lowest
   reported energy among all returned conformers, breaking
   ties by conformer order. Here "global minimum" means the best of this
   prescribed finite search, not a proof of the mathematical global minimum.
3. `phase3_scaffold_analysis.json` — Phase 3. Murcko-scaffold decomposition and
   SMARTS-based functional-group tagging of the genuine failures. Count and mean/max/min
   residual discrepancy per scaffold and per functional group, plus the top-5
   worst molecules. Top-level keys: `survey_statistics`, `scaffold_analysis`,
   `top5_worst_molecules`, `all_genuine_failures`, in the shapes
   `survey_protocol.json` gives: `most_affected_scaffold` is a scaffold SMILES
   string (`"acyclic"` for none), and `functional_group_stats` an object keyed by
   group name. **This JSON must not include QM9 molecule IDs** — identify
   molecules by SMILES and rank only. Rates and label means are conditional on
   the screen and the observations retained, not population prevalence; interpret
   a leading mean in light of its count.
4. `phase4_pes_results.json` — Phase 4. For each of the top-5 worst genuine
   failures ranked by residual discrepancy, run a constrained MMFF94 PES scan
   compressing the Phase 1 heteroatom pair from 8.0 Å down to 2.5 Å in 0.1 Å
   steps using `MMFFAddDistanceConstraint(relative=False, forceConstant=10000.0)`.
   Re-initialise the force field fresh at each step. Use the Phase 2 global-minimum
   geometry as the starting structure and RDKit indices after `AddHs`. Record
   the global minimum energy/distance, the quantum-forced energy at the exact
   QM9 distance, the conformational snap distance (arg-max |d²E/dd²|), the snap
   energy drop, and ΔE (quantum-forced − global-min). Top-level keys `rank_1`…
   `rank_5`, each with a `data` object containing `rank, molecule_id,
   canonical_isomeric_smiles, heteroatom_pair, qm9_heteroatom_distance,
   mmff94_global_min_distance, mmff94_global_min_energy, quantum_forced_energy,
   conformational_snap_distance, snap_energy_drop, delta_e`.
   Apply the independent-start scan, energy convention, and discrete derivative
   specified in `survey_protocol.json`; these define the reproducible scan.
5. `pes_scan_rank1.png`, `pes_scan_rank2.png`, `pes_scan_rank3.png`,
   `pes_scan_rank4.png`, `pes_scan_rank5.png` — one readable PES plot per rank
   (at least 200 × 150 pixels), showing the 56 physical energies against target
   distance and marking the QM9 distance even if outside the scan interval.
   Machine-readable scan arrays are optional, not a substitute for plots.
6. `phase5_final_report.json` — Phase 5. Top-level keys `survey_statistics`,
   `scaffold_analysis`, `top5_characterization`, `top5_pes_summary`, with the
   fields `survey_protocol.json` lists. `phase1_candidates` is the number of rows
   in `force_field_failures.csv`, and `top_functional_groups` the list of the five
   group names with the highest mean residual, in rank order.
   `top5_characterization` tells conformer preference from force-field distortion
   for the five Phase 4 molecules: start each from its QM9 B3LYP geometry (the
   XYZ coordinates, with the XYZ atoms mapped onto the atoms of the `AddHs`
   molecule of the second SMILES by bond graph) and minimize it with MMFF94 as
   `survey_protocol.json` specifies. Report, in `molecules`, one object per
   molecule with `rank`, `molecule_id`, the minimized heteroatom distance
   `qm9_relaxed_heteroatom_distance`, its MMFF94 energy above the Phase 2 global
   minimum `qm9_relaxed_energy_above_global_min`, and `failure_mode`:
   `conformer_preference` for an absolute change from the QM9 distance **< 0.5 Å**,
   otherwise `force_field_distortion`. These are operational labels for this
   coordinate, not tests of stationarity at the original geometry. The relaxed
   distance and the relaxed energy reconstructed by adding the signed gap to
   your Phase 2 minimum are assessed to 0.001 Å and 0.001 kcal/mol respectively,
   separately from the 0.5 Å classification rule. Under
   `top5_characterization`, add `failure_mode_distinction` text interpreting
   the five results using the sizes of the distance shifts and the signs and
   magnitudes of the relaxed-minus-sampled MMFF94 energy gaps. Explain the
   limits of the geometric and energetic inferences. Use consistent IDs and
   distinct ranks across the Phase 4 and 5 reports.

## Runtime Expectations
- Work within the run's wall-clock budget.
- Save intermediate results regularly.
- Independent molecules may be processed in parallel within the available CPU
  and memory limits; keep the per-molecule seeds and settings unchanged.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
