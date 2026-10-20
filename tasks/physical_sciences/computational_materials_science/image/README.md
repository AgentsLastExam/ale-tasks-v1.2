# Computational materials assets

`materialize_assets.py` reconstructs the released task inputs and isolated
reference data. The oracle copies references to check the scorer; it is not an
independent physics calculation.

The image builds the pinned QE/BerkeleyGW runtime using the task's installer,
which downloads and verifies the public 1.08 GB release archive. It does not
stage that archive in the task asset checkout. The runtime is installed before
task-specific files so the build layer can be reused. Builds require access to
the pinned upstream release.

Hosted validation compared the old and new runtime and task trees and passed
the scoring fixture. Full-resource validation and a fresh agent comparison with
the VM baseline remain necessary.
