# Amber MMGBSA historical workflow recovery

The variant-0 Codex/Astra-high VM run at
`gs://ale-unified-logs-1-1/codex/gpt-6-astra_reasoning-high/life_sciences__amber_three_stage_mmgbsa_workflow_instance_1/v0/20261017_013258/`
reports task revision
`sha256:790200537a04ae24e9533f3f7b7cc385ee10082e7001f886efb75df4bd9dff14`,
matching inventory, and completed evaluation at 1.0. Its evaluation took
0.3658 seconds; the frozen evaluator statically checks the four submitted files
and reference energy, rather than running the simulation. The event log says
output gathering was skipped because its output path was not configured, so
the actual final files and independent final hashes were not archived there.

The 168-record trajectory describes topology generation, a 250-frame NetCDF
trajectory, and a calculation with AmberTools. An initial energy-backend run
failed with a buffer overflow; a `sander` fallback showed a different solvent
dielectric default, so the agent used the original backend with shorter paths.
The recorded process output shows four workers, 250 trajectory frames,
progress for all three components and, finally, 750 frame/component outputs
completed across 12 worker files. A separate parallel driver finished, followed
by `MMPBSA.py -rewrite-output`. The trajectory's `cat` of the resulting 4447-byte
report shows `DELTA TOTAL = -116.3475 kcal/mol` and SEM `1.1988 kcal/mol`.
The agent also stated the GPU minimization and production stages were authored
but not run because `pmemd.cuda` was unavailable. These observations support
the reported computation path but do not authenticate the lost final files.

The trajectory includes file-change names; the corresponding successful
`apply_patch` arguments are in the archived telemetry. Replaying the three
file additions and the two ordered MMGBSA updates as data, with unique update
contexts, reconstructs these scripts:

| File | Bytes | SHA-256 |
| --- | ---: | --- |
| `submit_min.sh` | 4015 | `f462027fea5f3a00139bc0b18cdc9cbd9f31512c7c45ab87ed4ffb246f963376` |
| `submit_prod.sh` | 1255 | `8806cb49bb9bec0163a1f81f72d5b53016552eed6658e932729c0ad1be4bea3c` |
| `submit_mmgbsa.sh` | 2856 | `917f17c96db304211be3fdb77ad7242cdb913747f7fed2fa460c4b2ef77228e5` |

The historical listing records the same sizes; no final byte hashes were
recorded. The scripts pass `bash -n`, which does not execute them. The later
recorded calls run/check the scripts and write the result, with no explicit
script edits observed after the last patch; unobserved modification remains
possible. The `cat` output can also be reconstructed as a 4447-byte report
with SHA-256 `7bf7d3a710e4d7ad498d44b3da5d749b44efa4721c52afd845ddf6b45a190594`;
its identity is of the captured terminal text, not an authenticated artifact.
The separate historical four-worker driver is also recoverable from its patch
(1633 bytes, SHA-256
`7d66b07902caca7f4bd2eb744b26ad61aa457ac067a954d8108e00871f6938ca`)
and parses as Python. It is distinct from the submitted serial MMGBSA script.
No recovered code was executed or included in the repository.

An offline call to the frozen scorer on these four reconstructed texts and
the staged private reference returned 1.0 with no reasons, trajectory delta
`-116.3475`, and reference delta `-116.3296`. This corroborates the static
scoring outcome for the reconstructed text, not its provenance or a fresh
scientific calculation. The current oracle instead copies all four files from
the release reference archive, so the recovered submission is a distinct,
historical-workflow-based candidate.

The existing Docker migration summary also reports a 250-frame value of
`-116.3475`. Its underlying numerical-run log was not located for this audit;
the identical value alone cannot establish independent VM/Docker reproduction
or exclude source/cache confusion. The VM trajectory timestamps were generated
in a tight batch and do not give reliable per-step durations; its event record
reports a 2034.89-second agent process. The released solver inputs and wrapper
are hash-pinned, and the private draft #56 is fixed at revision
`500f06f4f1bf2f0d2209068ed02bd399680faf75`. The migrated image uses a locked
conda-forge AmberTools 23 installation rather than the VM's installation; the
ALE verifier also translates the migrated root in scripts for the original
path-sensitive parser.

For a later genuine replay, stage the fixed solver inputs in an isolated
environment with the intended AmberTools installation; verify the recovered
script hashes; adapt their hard-coded original launcher path or provide a
verified compatible path; and run the CPU MMGBSA script on the supplied
trajectory. If using the separately recovered parallel driver, first reproduce
its exact preparation and rewrite steps rather than assuming the serial
submission produced the historical report. Compare the full resulting report,
frame count, masks and delta with the recorded text and private reference, then
run both original static scoring and ALE validation. GPU MD stages require a
separately provisioned `pmemd.cuda` environment and were not established by
the historical 1.0. Do not treat any newly generated report as the archived
final output or publish it as a validated oracle before those checks pass.

No simulation, container, VM, upload or live judge was run for this audit.
