# v1.1 Python 3.12 runtime

The MARC and arbitration-fee tasks use the deadsnakes Python 3.12.13 runtime
installed in the original v1.1 Linux VM. Launchpad superseded and removed the
`3.12.13-1+jammy1` packages, so the two independent task materializers fetch a
small, versioned archive of just the original executable and standard library.
The archive is in the private task repository's
`v11-python312-runtime-jammy-amd64` release and is checked against SHA-256
`0e4951a877a3a94a76f641c8b2541481c40e3d6bbe4e1a97ebc568481c4cfdd3`.
`gh` therefore needs read access to `AgentsLastExam/ale-tasks-152`.

The source VM's dpkg database identifies both `python3.12` and
`libpython3.12-stdlib` as `3.12.13-1+jammy1`. Its release SHA-256 is
`6557e22ca4dc5a3faba79b36e8c57d859951d17ace9e218f2355db7b77a42bc0`;
the original release metadata is `releases/v1.1/assets.json` at upstream commit
`c53bb8d57a8cb456db207377a9901bcefb364ec1`. The archive also includes the
Debian copyright and Python licence files. It contains no task data or VM
configuration. Its file-level manifest records every source path and hash.

To independently reproduce it from a read-only mount of that VM:

```bash
python3 migration/v1.1/runtime/python312/build_runtime.py \
  /path/to/vm/root python312-v1.1-jammy-amd64.tar.gz
```

The script verifies every file before archiving and generates an empty
`sitecustomize.py`, matching the previously qualified Docker environment. Its
compressed output uses sorted paths, fixed ownership and timestamps. The
materializers also accept `ALE_V11_PYTHON_RUNTIME_ARCHIVE` for a local copy;
the archive hash is mandatory in both cases.
