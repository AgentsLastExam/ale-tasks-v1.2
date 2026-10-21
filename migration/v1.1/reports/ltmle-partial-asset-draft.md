# LTMLE partial task assets

Private [draft #110](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/110)
has immutable revision `8c9ced42e162b242ce836cef500c7162378b8d38`. It contains
92 release input files and 41 pinned R package source archives in each of the
solver and verifier stages, plus nine protected verifier reference files. All
275 files matched the current task's source and package lock SHA-256 values
before checkpointing and after a clean ALE pull; executable bits also matched.
It also contains nine candidate oracle files: six reconstructed scripts and
their replay's raw results, summary and report. A fresh pull matched all 284
files and executable bits against the checked local assets.
The asset commit was authored and committed by Weichen Zhang. The dataset is
private and the draft was not merged to its main branch.

The locked `nnls` source archive has SHA-256
`b6eb44ad23784fc64857a4c28193e3cccf7f2974a713d156ec4415b4ea3ab847`,
declares `NeedsCompilation: yes` and includes Fortran sources. Both Dockerfiles
now explicitly install `build-essential` and `gfortran` from the same pinned
Ubuntu snapshot as the existing dependencies. Both images subsequently built
and passed the runtime checks described in the build readiness audit.

This is a partial draft. The historical agent's exact final files were not
retained, so the oracle files are a reconstructed candidate. These outputs
passed local numerical checks with the built solver and verifier images, and a
separate live report-judge comparison passed. Complete ALE validation with a
live judge, numerical equivalence for arbitrary submissions, and a fresh
same-agent comparison remain open; see the build readiness and recovery audits.
