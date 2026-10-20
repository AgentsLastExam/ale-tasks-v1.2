# v1.1 FDS source image

The Dockerfile downloads the pinned official FDS/Smokeview distribution and
Python 3.14.3 archive during the build. It checks both archives, the complete
1,231-file FDS tree, and the five VM installation metadata files before use.
The installation archive is removed after extraction and Python's archive stays
in an intermediate build stage, not the final image.

In a clean task checkout, with access to the v1.1 release data and the reference
archive password in `ALE_REFERENCE_ARCHIVE_PASSWORD`, run:

```sh
uv run --no-project --with py7zr==1.0.0 python image/materialize_assets.py
docker build image
```

Only task inputs and isolated verifier scenarios are staged as task assets.
The independent oracle exercises scoring without running a CFD simulation.
Full-resource and new same-agent validation remain required.
