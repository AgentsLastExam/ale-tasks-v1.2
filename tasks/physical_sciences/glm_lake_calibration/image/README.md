# GLM asset materialization

Run `materialize_assets.py` with `ALE_REFERENCE_ARCHIVE_PASSWORD` set to build
image, verification and oracle assets. The image and verifier runtime trees are
stored as deterministic tar archives with pinned SHA-256 values. The protected
verifier metrics and oracle namelist remain separate assets. Extraction checks
the archive hash, every member, and its expected mode before use.

To reuse a previously downloaded release tree containing `input/` and
`software/`, pass `--release-tree /absolute/path/to/release`. Every file name
and SHA-256 must match `release-file-sha256.json`. Add `--hardlink` to stage
non-executable files by hard link when source and staging are on the same
filesystem. Treat linked files as immutable until materialization finishes.

Use `--libgfortran-package /path/to/package.deb` and
`--reference-archive /path/to/reference.7z` to reuse the original archives
without network access. Both are checked against pinned hashes; the reference
archive still requires the password.

Run `python3 image/test_materialize_assets.py` and
`python3 image/test_archive_tools.py` for the network-free tests. This archive
layout is a candidate. Its six assets are in private draft
[#131](https://huggingface.co/datasets/agents-last-exam/ale-tasks-152/discussions/131)
at revision `51e0bc2b8df3d9749826750fc9c85d0f8c903156`; a clean ALE pull and
local scorer checks passed. A task-layer no-cache solver build and an earlier
ALE untouched/oracle run with this draft also passed. The no-cache build reused
the locally available base image, and the ALE run used previously prepared
images; neither establishes a fully cold source-to-image build or a fresh
same-agent comparison.
