# BSE task assets and runtime

`materialize_assets.py` reconstructs the task-specific inputs, software and
isolated reference data from the v1.1 release. The oracle copies those
references to exercise the scorer; it does not run a BSE calculation.

The image builds the pinned QE/BerkeleyGW runtime and the VM Python 3.10
packages from hash-checked public upstream releases. The 1.08 GB QE archive
and expanded Python package tree are not staged as per-task assets. Identical
runtime layers can be reused between the BSE tasks and the QE runtime layer
can also be reused by the computational materials task. Builds require access
to the pinned upstream releases.

Hosted validation compared 56,784 old and new runtime, Python and task
paths (contents, modes, ownership and symlinks) and scored untouched/oracle 0/1
with 2 CPUs and an 8 GiB host. The oracle copies references and tests the
scorer. Full-resource validation and a fresh agent comparison with the VM
remain necessary.
