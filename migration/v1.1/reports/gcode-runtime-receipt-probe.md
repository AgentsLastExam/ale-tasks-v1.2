# Gcode variant-0 runtime and receipt probe

The frozen evaluator invokes the `collision_python` configured by setup, while
the migrated wrapper previously hard-coded a Python path. The wrapper now
uses the interpreter in `software/preview.json`, matching the setup-selected
runtime and the original evaluator. It also selects only the original four
runtime keys and derives source and library paths from the task input, ignoring
conflicting values and extra preview fields. If a valid score has diagnostics that
cannot fit in an ALE verification record or contain nonfinite values, the
wrapper preserves the score and omits the raw diagnostics.

With `ale_verify` installed, run:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 migration/v1.1/tests/gcode_runtime_receipt_probe.py \
  --source-repo "$V11_SOURCE_REPO"
```

The probe executes frozen `evaluate_native_task` and the migrated `main` with
simulated native worker output and real ALE result writing. Synthetic positive,
negative, nonfinite diagnostic and oversized diagnostic receipts yielded the
same scores (1, 0, 0.5, 0.5). Both launch paths were checked against a
nondefault configured interpreter; their runtime requests matched despite
conflicting input paths and an extra field in preview.json. The reference path
is intentionally staged separately by ALE and its bytes were compared. No VM, FreeCAD, LinuxCNC, real worker,
reference geometry, or solver output was exercised.
