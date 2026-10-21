# LTMLE partial task assets

Private [draft #110](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/110)
has immutable revision `85b57898a80df18ed96b97a1593973322ddd88d7`. It contains
92 release input files and 41 pinned R package source archives in each of the
solver and verifier stages, plus nine protected verifier reference files. All
275 files matched the current task's source and package lock SHA-256 values
before checkpointing and after a clean ALE pull; executable bits also matched.
The asset commit was authored and committed by Weichen Zhang. The dataset is
private and the draft was not merged to its main branch.

The locked `nnls` source archive has SHA-256
`b6eb44ad23784fc64857a4c28193e3cccf7f2974a713d156ec4415b4ea3ab847`,
declares `NeedsCompilation: yes` and includes Fortran sources. Both Dockerfiles
now explicitly install `build-essential` and `gfortran` from the same pinned
Ubuntu snapshot as the existing dependencies. This adds build dependencies to
the resulting images; the exact size increase and actual installation have not
been measured by a build.

This is a partial draft. There are no oracle output assets, and the historical
agent's exact final files were not retained. Reconstructed scripts and outputs
passed local numerical checks with the built solver and verifier images, and a
separate live report-judge comparison passed. Complete ALE validation with a
live judge, numerical equivalence for arbitrary submissions, and a fresh
same-agent comparison remain open; see the build readiness and recovery audits.
