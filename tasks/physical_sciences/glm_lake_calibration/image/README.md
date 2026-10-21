# GLM asset materialization

Run `materialize_assets.py` with `ALE_REFERENCE_ARCHIVE_PASSWORD` set to build
the task's image, verification and oracle assets. Without options it downloads
the release input and software trees as before.

To reuse a previously downloaded release tree containing `input/` and
`software/`, pass `--release-tree /absolute/path/to/release`. Every file name
and SHA-256 must match `release-file-sha256.json` before and after staging;
files are copied with their source modes by default. The manifest pins file
contents but does not record executable bits; retain the release tree's modes.
Add `--hardlink` to reuse file inodes except for the four files whose modes are
set, when source and destination
are on the same filesystem. Cross-filesystem links fail instead of falling back
to copies. The four task executables are always copied before setting their
modes, leaving the source inode unchanged. In hard-link mode treat both trees
as immutable: later writes, chmod or chown to either linked copy would also
change the other.

Use `--libgfortran-package /path/to/package.deb` and
`--reference-archive /path/to/reference.7z` to reuse those original archives
without network access. Each is copied to staging and checked against its
pinned SHA-256 before extraction; a mismatch fails without falling back to a
download. Both options can be combined with `--release-tree` for a fully
local reconstruction. The reference archive still requires the password.

Run the local, network-free checks with
`python3 image/test_materialize_assets.py` from the task directory.
