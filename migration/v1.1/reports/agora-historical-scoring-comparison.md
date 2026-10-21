# AGORA: historical and Docker outputs against frozen scoring

The Codex/GPT-6 Astra high variant-0 VM trajectory records score
`0.33111111111111113`. The local telemetry contains one successful add-only
patch for the output JSON. The probe treats the patch as data and reconstructs
24,343 bytes, SHA-256
`a525325a0ce4d8513ec7acf0184a56a05b3f8cab5de95e70a75e7046ab51a82d`.
This is the reconstructed patch content; the historical final file was not
independently archived and its final bytes are not authenticated. The two
protected reference JSON files match their manifest hashes. The frozen v1.1
scorer at commit `c53bb8d57a8cb456db207377a9901bcefb364ec1` is byte-identical
to the migrated scorer (SHA-256
`59c995d081c7701c0849f118df2cd818f2d00796b3204ebd35b580ef6fa8f53e`).

The real frozen `evaluate` and ALE wrapper both give the reconstructed
candidate `0.33111111111111113`, equal to the VM's recorded total. Their
underlying scorer results match in full on this input. The separately retained
Docker Codex/Astra-high output gives the same total and the same classification,
precision, gap, matrix and mean scores, although its JSON bytes differ.
For document 768, the historical reconstruction passes 12 of 17 evidence
checks and the Docker candidate passes 13 of 17. Both remain under the 80%
evidence gate. The recorded VM scorer did not retain its detailed metrics, so
these detailed historical values are replay results rather than recovered VM
scorer diagnostics.

## Reproduction

The script reads protected references, telemetry and optional Docker output
from local paths, recovers the patch in temporary storage, and uses a local
session substitute. It requires an interpreter containing `ale_verify`:

```bash
CACHE=/home/weichen/ale-overall/ale-worktrees/v11-tasks/.ale-cache
AGORA="$CACHE/v11-agora-reconstructed3"
/home/weichen/ale-overall/ale-worktrees/v11-asset-modes/.venv/bin/python \
  migration/v1.1/tests/agora_historical_scoring_probe.py \
  --telemetry "$CACHE/v11-agora-source/baseline-telemetry.jsonl" \
  --reference "$AGORA/tasks/legal/agora_governance_classify_instance_1/verify/assets" \
  --v11-source /home/weichen/ale-overall/ale-worktrees/pr-92-v1.1-qemu \
  --docker-output "$AGORA/agent-runs/agora-astra-high-1/agora-governance-classify-instance-1-2066c80b/artifacts/output/agent_output.json" \
  --scratch-dir /tmp
```

No protected content is copied into the repository. This check does not launch a
container or VM, capture artifacts, invoke a model, validate the new image or
prove parity for other agent outputs. A prior hosted replay of this historical
submission is described separately in the migration summary; a fresh same-agent
run using final released image and assets remains necessary.
