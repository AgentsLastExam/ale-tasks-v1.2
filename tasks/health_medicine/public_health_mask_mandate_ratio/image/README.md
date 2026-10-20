# v1.1 mask mandate task image

The Dockerfile builds a pinned R 4.5.3 runtime and 31 task packages from
verified public sources. It checks source hashes and installed versions. The
pinned spatial 7.3-15 source requires its original `Sfloat` and `Sint`
typedefs when compiled with R 4.5 headers; the installer supplies them only
for that package. Compiler and source archives stay in intermediate stages.

In a clean task checkout, with access to the v1.1 release data and the
reference archive password in `ALE_REFERENCE_ARCHIVE_PASSWORD`, run:

```sh
uv run --no-project --with py7zr==1.0.0 python image/materialize_assets.py
docker build image
```

Only task inputs, the verifier reference and the positive fixture are staged
as task assets; the reference is kept outside the solver image. On the hosted
test runner, a recorded VM analysis produced six matching numerical results
within 1e-8 and the same 1/3 score; ALE untouched and positive fixture runs
scored 0 and 1. A full-resource run and a new same-agent comparison remain
required.
