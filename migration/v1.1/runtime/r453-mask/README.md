# v1.1 R 4.5.3 runtime for the mask mandate task

The mask task uses R 4.5.3 and packages staged from the original v1.1 Linux VM.
The CRAN Jammy repository still exposes `r-base-core` version
`4.5.3-1.2204.0` and the VM's recommended R package versions. The task also
uses installed CRAN packages, some of which were rebuilt at different times;
matching the package version alone does not reproduce their installed bytes.
To retain the previously qualified runtime, the task materializer fetches a
versioned archive of those original runtime files from the private task
repository's `v11-r453-mask-runtime-jammy-amd64` release. The archive SHA-256
is `b8606b6ed7d71a47b19f19098917218de5a1f9881cafe6edb25bf4e1a0d6dfe6`.
The archive includes package licence files and the VM's R copyright and GPL-2
licence. It contains no task inputs, protected references or VM configuration.

The source VM SHA-256 is
`6557e22ca4dc5a3faba79b36e8c57d859951d17ace9e218f2355db7b77a42bc0`;
the original release metadata is `releases/v1.1/assets.json` at upstream commit
`c53bb8d57a8cb456db207377a9901bcefb364ec1`. The file-level manifest records
each source path, digest and mode. For the previously staged R `COPYING` file,
the earlier extraction followed an absolute host link and used the host licence;
this archive instead uses the original VM's licence. All other 2,358 staged R
runtime files match byte-for-byte.

Reproduce the archive from a read-only mount of the original VM:

```bash
python3 migration/v1.1/runtime/r453-mask/build_runtime.py \
  /path/to/vm/root r453-mask-v1.1-jammy-amd64.tar.gz
```

The build checks every source file and uses fixed archive ordering, ownership
and timestamps. The task materializer also accepts a local copy via
`ALE_V11_R453_MASK_RUNTIME_ARCHIVE`; its SHA-256 is mandatory either way.
Rebuilding assets and copying the reference is an infrastructure check, not a
fresh agent-parity evaluation.
