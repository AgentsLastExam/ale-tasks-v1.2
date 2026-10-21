# Atwood historical VM output: scorer comparison

The Codex/GPT-6 Astra high variant-0 VM trajectory records a completed score
of 1.0. It contains a successful `cat` of four submitted files. Parsing that
record recovers `paper_coefficients.json` (1,501 bytes),
`code_coefficients.json` (3,838 bytes), `coefficient_matches.csv` (727 bytes),
and `verdict.json` (673 bytes). Their sizes agree with the later historical
listing, but no independent final-file hashes were captured. The listing and
subsequent command do not establish that the files were never changed outside
the observed trajectory.
The probe pins the downloaded trajectory's SHA-256 to
`b101c0416432e3254ed1f60bffff953eeb36795fecb2fcbc8cd1cd94d98f8e3a`.

Two required files, `execution_log.txt` and `repair_log.json`, were not
captured in full. The probe uses explicitly labeled surrogate files for those
checks: a nonempty execution log and a repair JSON with the task ID and repairs
list. This exercises what the scorer checks for those files, but it is **not**
a recovered complete submission and does not establish historical support-file
contents or equality. It also does not re-run the agent's calculations.

The probe checks both protected reference JSON files against the task manifest,
and checks the frozen v1.1 scorer at commit
`c53bb8d57a8cb456db207377a9901bcefb364ec1` equals the migrated scorer byte for
byte (SHA-256
`389bc0444d4c9dfcc94bb91e09a2ce36d00ae63f02f6af492585dc1548f16198`).
It runs the actual frozen `evaluate` entrypoint and the ALE verification wrapper
on the reconstructed four files and two surrogates. Both return 1.0, the
historical score; the directly invoked scorer and ALE's raw details match:
six of six paper estimates, six of six rounded code estimates, and the verdict
all pass. The historical VM scorer's component diagnostics were not retained,
so their equality is not established.

## Reproduce locally

The script reads the trajectory, task reference and frozen checkout from local
paths and stores reconstructed output only in a temporary directory. The caller
needs a Python environment providing `ale_verify`. This invocation was run with
the local Python 3.12 environment at `v11-asset-modes/.venv`:

```bash
CACHE=/home/weichen/ale-overall/ale-worktrees/v11-tasks/.ale-cache
/home/weichen/ale-overall/ale-worktrees/v11-asset-modes/.venv/bin/python \
  migration/v1.1/tests/atwood_historical_output_probe.py \
  --trajectory "$CACHE/v11-atwood-trajectory.json" \
  --reference "$CACHE/v11-atwood-reconstructed/task/verify/assets" \
  --v11-source /home/weichen/ale-overall/ale-worktrees/pr-92-v1.1-qemu \
  --scratch-dir /tmp
```

No protected reference, reconstructed output or telemetry is committed. The
probe uses a local process in place of the VM session interface, does not access
the 432 MB replication archive, and does not execute a container or a new model
run. This confirms scorer consistency for the available historical numeric
submission content with the described surrogates, not solver/image feasibility
or general same-agent parity. A fresh same-agent run using the released image
and assets and a full-artifact comparison remain outstanding.
