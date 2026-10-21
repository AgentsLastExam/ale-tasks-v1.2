# OpenROAD variant-0 score protocol

The ALE wrapper now applies the frozen v1.1 scorer output protocol: it parses
complete JSON or a JSON line among logs, requires `normalized_score` to be a
number rather than a boolean or string, and validates `total_score` as the
original evaluator does. Previously a boolean or numeric string could be
accepted and a pretty-printed payload could be rejected. When diagnostics are
non-finite or exceed the SDK's raw-value limit, the wrapper now omits those
diagnostics while retaining the valid score, which the original evaluator accepts.

Run the synthetic protocol comparison with the frozen commit available in a
local Git repository:

```sh
PYTHONDONTWRITEBYTECODE=1 python3 migration/v1.1/tests/openroad_score_protocol_probe.py --source-repo "$V11_SOURCE_REPO"
```

The test calls the frozen `evaluate` and ALE `evaluate` with simulated process
output. Seven valid cases, including pretty-printed and logged JSON, returned
the same score; nine invalid payloads were rejected by both. All seven valid
cases also wrote the expected score using the actual ALE verification SDK.
The local Python environment must have `ale_verify` installed. It does not run
OpenROAD, a real submission, a VM, or ALE artifact transport, and does not
establish that the final shared image contains the required tools or assets.
