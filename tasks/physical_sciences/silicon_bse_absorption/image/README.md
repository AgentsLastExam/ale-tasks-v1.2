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

Full image, scorer and fresh-agent comparisons with the VM remain necessary.
