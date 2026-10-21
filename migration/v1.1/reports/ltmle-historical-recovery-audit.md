# LTMLE historical script recovery

A Codex/Astra-high run for variant 0 reports a completed score of 1.0 at
revision `sha256:f031305162222c901accf495202aa73fba033da0016c2c3e34d1e4c8c852502c`,
matching the inventory. Its archived run is at
`gs://ale-unified-logs-1-1/codex/gpt-6-astra_reasoning-high/health_medicine__ltmle_targeted_bootstrap_simulation_study/v0/20261017_013258/`.
This is a historical score, not a score of the reconstructed files below.

Six R scripts were reconstructed from the successful `apply_patch` tool-result
arguments in the archived telemetry. The recovery treated patches as data,
allowed only the six expected filenames, applied add/update hunks in recorded
order, and required each update context to occur exactly once. Two initial
patches added the six scripts; two subsequent patches updated the analysis
script. Other successful patches concern smoke-plan CSV files. Later recorded
shell calls were checked: they run R, move generated results or copy scripts
into the portable test directory; none explicitly modify the six source files.
The recovered filenames, sizes and hashes are:

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `02_variance_methods_longitudinal.R` | 6,548 | `845cd46f98b89c3852011d41ebc23ba55c6bfb483ce2793643571949bdfba6e6` |
| `03_simulation_runner_longitudinal.R` | 10,765 | `d0e7d1ee436e453ee4e96de38eb84d75d85916ce12e082d888fd72478b003c78` |
| `04_analysis_functions_longitudinal.R` | 19,191 | `fae94be8fdd2058d8ebec6052ed4716a26b706053cedbc6e21eade5c790a1206` |
| `05_run_full_simulation_longitudinal.R` | 1,970 | `8bb5554d8148cb31f939dc267ef79e8a80bc3cda6e720f42efe7a656f154d081` |
| `06_analyze_part2_results_longitudinal.R` | 810 | `22b373528228afa3eb08df008252760432a90ed85b5ac39c5d4c9b0396b4a544` |
| `06b_analyze_by_sample_size.R` | 1,521 | `3928d2271426e9dfc674185e49952e8051e828e24dd287b18a618772dbf2861f` |

The final historical listing is consistent with these sizes, but the archived
run did not include independent final-file hashes. The files are therefore a
reconstruction from the observed operations, not authenticated final bytes.
All six parse successfully using `Rscript --vanilla` and R's `parse()`; this
check used local R 4.5.2, did not evaluate the recovered scripts, and does not
validate numerical behavior. No solution code or private telemetry was added
to the repository. The final `raw_results.csv`, `summary.csv`, and `report.pdf`
were not retained. The original trace reports 800 public raw rows, 99,800
finite paired bootstrap draws, 1,200 full-data targeting steps, and an exact
rounded summary match; those are historical observations, not a new replay.

The original frozen evaluator first checks the six scripts, public raw data,
summary and report, validates the public raw/summary against its contract,
then executes a hidden smoke rerun and judges report precision. The migrated
verifier retains the same numerical scoring helpers and restricted hidden
rerun, followed by an ALE structured judge; judge transport differs from the
original and is not established as equivalent. The current oracle copies
`assets/output/*`, so the scripts alone do not provide its required
`raw_results.csv`, `summary.csv` and `report.pdf`.

The proposed runtime is R 4.3.2 with the locked package sources and task
`lmtp` source; the image build checks 41 package versions and 18 function
fingerprints. Its R binary is not byte-identical to the historical VM runtime.
The revised solver and verifier images have now been built; the solver passed
the reconstructed scripts' runtime and targeting self-tests. Their public replay
passed the frozen raw contract and produced the exact expected summary. After a
scratch-directory ownership fix, a real restricted hidden rerun also passed; the
reconstructed report also passed the original and ALE judges in a separate live
GPT-6 Astra high comparison. To qualify a private oracle, ALE untouched/oracle
validation with the final verifier and configured live judge remains.
Record separately any discrepancies caused by runtime or judge changes.
The recovery audit itself did not run a VM, Docker, upload, numerical simulation,
or live judge; subsequent build and replay progress is documented in
`ltmle-build-readiness-audit.md`.
