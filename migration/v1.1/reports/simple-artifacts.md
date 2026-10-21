# Single-field artifact contract

This revision supersedes the artifact-selection stack. `artifacts` contains only
absolute files, directories and globs. All 77 manifests that used extra artifact
fields have been converted; all 119 active v1.1 task folders pass both schema and
loader checks. Three GPU tasks remain deferred. This does not qualify all builds,
assets, or agent scores.

ALE follows links, copies as framework/root on Linux, and skips missing or failed
copies. There are no placeholders or snapshot metadata dependencies in graders.
`artifacts.collect = "none"` is the run default. Runs and validation of separate
verifiers needing outputs must explicitly select `artifacts.collect = "host"`.

Task changes:

- Relative file and directory selections are now absolute `artifacts` entries.
  Actual types are copied; file-looking names can be directories.
- Go uses `output/*.sgf` and shared verification. Its original candidate selection
  inspects the live output directory, so it needs no host snapshot metadata. The
  pinned `sgfmill==1.1.1` dependency moves into the solver image; scoring/reference
  code remains withheld until verification.
- SAP uses shared verification and excludes links in its own scorer's regular-file
  enumeration, preserving the original `find -type f` rule. ALE's copy behavior
  stays uniform. Both former dedicated verifier Dockerfiles are removed.
- MPC and metro enumerate the actual inputs and outputs their scorers read.
- SUMO and IHDP use `output/*`, which excludes top-level hidden runtime caches.
- HST and Simglucose retain declared directories without exclusions. This can copy
  more runtime files when host collection is enabled. Their runtime layout and
  storage costs still need task-level qualification; no engine exclusion field is
  reintroduced and no new parity result is claimed for those complete environments.

`historical-artifact-probes/` retains 59 probes tied to the withdrawn engine stack.
Their reports apply only to the old recorded revisions. They cannot establish
current parity. Current tests use the single-field contract; do not implement a
compatibility adapter that brings the removed options back.

Validation performed with the consolidated engine worktree:

- 119 active task manifests accepted and task folders loaded.
- 140 source-level checks passed: all active task contracts, Go candidate selection,
  SAP regular-file selection, four building missing-output comparisons, and eight
  Simglucose runtime-gate comparisons against frozen v1.1 source. These use local
  temporary files, not full task images or agents.
- Engine regression evidence is recorded in the consolidated engine PR. It includes
  real Docker tests of privileged copy and shared/separate verification.

Outstanding: rebuild the changed Go image; rerun task-specific untouched/oracle and
Codex/Astra comparisons using this engine commit. Full VM and Windows integration
and broad v1.1 score equivalence have not been re-established by these checks.
