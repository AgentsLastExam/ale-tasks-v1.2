# Heisenberg exact diagonalization: VM and Docker evidence

The archived variant-0 Codex/Astra-high VM run at
`gs://ale-unified-logs-1-1/codex/gpt-6-astra_reasoning-high/physical_sciences__exact_diag_heisenberg_j1j2/v0/20261011_045251/`
reports revision
`sha256:74e26ba251e5eacaa19f9bf028bc240db00e2b2d819a410a0ab039be1552fb85`,
matching inventory, completed evaluation, and score 1.0. Its trajectory has 39
entries and reports 496.9 seconds. The prior fresh Docker Codex/Astra-high
summary reports 1.0, 21 steps and 185.5 seconds; the underlying Docker
trajectory and outputs were not located for this audit. The schemas and timing
boundaries differ. Equal scores alone do not establish parity.

The VM agent inspected the specification, found the documented
`software/python` launcher missing, and used `/usr/bin/python3.10`. Its
trajectory describes an ascending-integer basis, reorthogonalized Lanczos,
and independent numerical and sum-rule checks. It reports ground energy
`-8.37751308223333`, sector gap `0.17366373391496`, ground-state residual
`1.2e-14`, and maximum dynamical sum-rule error `3.262%`; these are agent
observations, not separate verifier metrics. The record says all four required
files were written, but the event log reports output gathering skipped because
the output path was unconfigured. VM final bytes, scorer tier details and
direct comparison with the Docker outputs are unavailable.

The frozen entrypoint checks the four outputs and four protected references,
copies them out of the VM, optionally copies verification metadata, and calls
the scorer. Missing files, retrieval errors and scorer exceptions yield zero.
The current ALE task selects those four output paths from the task root and
uses the same scorer; the source scorer and migrated `verify_outputs.py` both
have SHA-256
`eccb476b0c034279144954791a329627665d126a5895bf6eb70f0d923289fa03`.
The ALE wrapper retains the missing-file/error zero and optional metadata
behavior. The scorer awards 1.0 when all three tiers pass and 2/3 when the
first two pass and the third fails. Earlier local capture/restore comparisons
against the original entrypoint covered eleven full, partial, missing, invalid
and linked-file cases with host NumPy 2.5.4; they are not a full image test.

The migrated solver image stages the original problem specification and pins
Python 3.10 NumPy 2.2.6/SciPy 1.15.3; its verifier uses the base Python with
NumPy 2.2.6. The source manifest pins the specification, metadata and four
reference outputs. Private asset draft #7 is fixed at revision
`c7fbd7e535fc7ab664398765a4b12fa5202454cc`. The oracle copies the four
reference files, testing scorer plumbing rather than independently solving the
Hamiltonian. The prior clean Docker untouched/oracle validation `validate-cc31e041`
returned 0/1 before later artifact and verifier changes. A later hosted
real-asset validation recorded 0/1 on a reduced-resource runner with task
snapshot `ee8ec8f`; it is neither a fresh same-agent run nor full-resource
validation of the current revision.

No container, VM or solver was run in this audit. A stronger comparison needs
retained independently produced output arrays and detailed tier reports from
both environments, a current task/image and fixed asset revision, and a fresh
same-agent run. The missing historical output prevents byte-level comparison.
