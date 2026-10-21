# M&A audit: shared verifier and captured evidence

The task currently omits `verify.environment_mode`, so ALE defaults to a
shared verifier. The engine captures `output/audit_report.md` before scoring,
but the shared verifier reads the live report in the solver container; it does
not restore the snapshot before calling the scorer. The frozen v1.1 evaluator
also reads the live report at evaluation time, copies its bytes into a temporary
file and scores those bytes. This means that a surviving process that changes
the report between capture and verification can cause ALE's retained snapshot
to differ from what was scored. It does not by itself demonstrate a difference
between frozen and ALE scoring for the same read time.

A local probe used the task's real protected reference after checking its
manifest SHA-256 and verified the frozen scorer is byte-identical to the ALE
copy. It captured the evaluator-derived 1.0 scoring probe, changed the live
report to an empty string, then ran both frozen `evaluate` and the current
ALE wrapper on that same changed report. The retained snapshot scores 1.0;
both actual entrypoints score 0.0. This establishes the capture/score mismatch
for this synthetic post-capture mutation, not that a historical agent or the
production provider actually left a modifying process behind. The 1.0 probe
is reference-derived, not a historical agent submission.

```bash
ASSET_ROOT=/home/weichen/ale-overall/ale-worktrees/v11-tasks/.ale-cache/v11-ma-reconstructed/tasks/business_finance/legal_ma_consistency_audit_01
/home/weichen/ale-overall/ale-worktrees/v11-excluded-missing-root/.venv/bin/python \
  migration/v1.1/historical-artifact-probes/legal_ma_shared_capture_probe.py \
  --asset-root "$ASSET_ROOT" \
  --source /home/weichen/ale-overall/ale-worktrees/pr-92-v1.1-qemu \
  --scratch-dir /tmp
```

The filtered collector and scoring functions are real; the sandbox interface
and mutation are local stand-ins. No model, VM or Docker container was run.
Changing to a separate verifier would change the evaluation instant from the
live file to the captured snapshot and requires its own full image/runtime and
behavior validation, so this audit does not make that change.
