# Yi manuscript Windows VM draft: asset and scorer audit

On 2026-10-20, the frozen v1.1 source was read with `git show` at
`c53bb8d57a8cb456db207377a9901bcefb364ec1`. The migrated scoring helper is
byte-identical to the frozen helper. Both entrypoints read the two submitted
outputs and three protected reference files, and neither reads the visible
source texts during scoring. Setup expects the manuscript inputs and viewer
launcher under `E:\agenthle\education_info\yi_manuscript_translation_1\base`;
it copies input and software to the agent's task directory.

The prior clean pull of private draft #47 at immutable revision
`0a8262a62526f51e39a15f18d8493e4c701f2e0b` was checked locally against the
publication job's pinned SHA-256 values. All five files matched and were
non-executable: three verifier references and two oracle outputs. A local
session substitute using those actual files, the frozen evaluator and the
current ALE verifier produced matching scores for oracle (1), missing report
(0), and an incorrect bounding box with the oracle report (0.5). To repeat,
set `ALE_V11_SOURCE_REPO` to the frozen release checkout and
`ALE_V11_YI_ASSET_TASK` to the clean-pulled task directory, then run
`migration/v1.1/tests/yi_scoring_probe.py` in an ALE Python environment. The
probe checks the fixed hashes and does not print protected asset contents.

The draft's image reference remains `:pending`. The earlier recorded QEMU
untouched/oracle 0/1 run `validate-d0023432` preceded the fixed asset pull;
it is not a validation of this asset revision or of the final shared image.
No new VM run was attempted: this environment lacks `/dev/kvm`, and system I/O
pressure was high. Real ALE/QEMU validation remains necessary with the final
image and this immutable asset revision, including setup and viewer launch,
artifact capture, current scoring, and a same-model comparison. Shared-image
guestd startup reliability and isolation of private references are also open.
