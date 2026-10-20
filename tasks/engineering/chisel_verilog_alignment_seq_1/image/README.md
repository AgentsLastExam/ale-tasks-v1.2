# Chisel task image

The solver image downloads the pinned official firtool, OSS CAD Suite, sbt,
Ubuntu Java and Maven artifacts during build. It verifies each SHA-256 and
removes the compressed downloads in the same layer, so the VM-derived 3.15 GB
toolchain archive is not a task asset. The firtool, Yosys and sbt binaries are
checked against the release VM hashes. An offline sbt compile checks the locked
Scala/Chisel dependency closure.

Run `materialize_assets.py` with `py7zr==1.0.0`, authenticated GCS access and
`ALE_REFERENCE_ARCHIVE_PASSWORD` to reconstruct the eleven solver files and
isolated verifier and oracle assets. The reference-derived oracle checks the
scorer; it is not an independent solution. The script refuses to overwrite
assets. Alternatively, pull the private immutable task asset revision recorded
in `migration/v1.1/reports/private-asset-drafts.md`.

The build-only `--runtime-only DESTINATION CACHE` mode fetches the public
runtime closure with a SHA-256-addressed resumable cache. The image uses a
build-local cache removed in the same layer; `ALE_V11_CHISEL_WORKERS` selects
one to eight parallel downloads (default two). Public URLs and Ubuntu snapshot
availability remain external build dependencies.
