# Internal employee: historical results and real hidden suite

The variant-0 Codex/Astra-high VM episode reported a score of 1.0. The local
`results.json` used here was reconstructed from the archived telemetry's patch,
not retrieved as an independently authenticated final VM artifact. Its SHA-256
`43ac654ad6c30ac4a61ae3f129ec5358ee4f4a927535516e4ea395ea4e920608`
matches the migration manifest's recovered-output hash, and it contains 35
sessions and 54 turns. The protected suite's SHA-256
`560fd5783bb713bd315a86e8b403081883250436118654f9237721f1f850f0bc`
also matches the source manifest. The recovered output and suite remain local.

The frozen original `run_hidden_suite.py` at commit
`c53bb8d57a8cb456db207377a9901bcefb364ec1` is byte-identical to the
migrated scorer, SHA-256
`5fcb5c856307c7724b944060f97b9edf19cefac99181f7799e82c9c14d268dc8`.
The probe runs the actual protected shell suite through the frozen evaluator
and current ALE wrapper, then verifies matching scores and pass counts. It
also checks the metrics actually written into ALE's verification JSON.

| Input | Total | Passed | Failed | Reported pass rate | Frozen/ALE score |
| --- | ---: | ---: | ---: | ---: | ---: |
| Reconstructed historical output | 102 | 99 | 3 | 97% | 1.0 |
| Empty JSON object | 102 | 36 | 66 | 35% | 0.0 |
| First half of historical sessions | 102 | 71 | 31 | 69% | 0.0 |
| Invalid JSON | — | — | — | — | 0.0 |

The suite returned exit code 1 for both failing valid-JSON cases, and the
original scorer uses parsed pass rate rather than the suite exit code for its
binary decision. Both wrappers preserved this behavior. The original VM's
individual check outcomes were not retained, so the replay's 99/102 cannot be
attributed directly to the historical evaluator, even though its total score
matches. Prior records report that this same recovered output scored 99/102 in
an earlier Docker image; the current check is not a new Docker run.

## Reproduce

Use an interpreter containing `ale_verify` and a local `jq` and `bash`. The
local run used Python 3.12.15 and jq 1.8.1; the earlier Docker image used jq
1.6. The script reads the results and protected suite via arguments and writes
only disposable files under the selected temporary directory:

```bash
TASK_CACHE=/home/weichen/ale-overall/ale-worktrees/v11-tasks/.ale-cache/v11-employee-reconstructed/tasks/business_finance/internal_employee_agent_instance_1
OPENBLAS_NUM_THREADS=1 \
  /home/weichen/ale-overall/ale-worktrees/v11-asset-modes/.venv/bin/python \
  migration/v1.1/tests/employee_historical_suite_probe.py \
  --results "$TASK_CACHE/oracle/assets/results.json" \
  --suite "$TASK_CACHE/verify/assets/test_suite.sh" \
  --v11-source /home/weichen/ale-overall/ale-worktrees/pr-92-v1.1-qemu \
  --scratch-dir /tmp
```

The frozen session interface is substituted by local subprocesses; the ALE
wrapper is invoked directly. The probe does not run the Docker image or VM,
collect artifacts, fetch assets, call a model, or establish behavior across
other agents and outputs. A fresh same-agent run on the published image and
assets remains a separate requirement.
