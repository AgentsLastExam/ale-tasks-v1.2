# Source-reconstructed Chisel image

`Dockerfile.source` matches the task's default `Dockerfile`. It reconstructs
the locked public toolchain during build rather than copying the VM-derived
archive. The task-scoped inputs and references are documented in `README.md`.

The hosted reduced-resource test built this source recipe, compiled the
supplied Chisel project offline and passed ALE untouched/oracle 0/1. The oracle
copies the protected answer. Full-resource validation and a fresh Codex/Astra
high comparison with the original VM remain necessary.
