# v1.1 MARC task image

The solver and verifier images install the same pinned Python 3.12.13 runtime
from an archive reconstructed and hash-checked against the original VM. Both
Dockerfiles check the archive hash and bind-mount it during the build, so the
archive is not retained in image layers. The task materializer stages one copy
and links it into the second build context where the filesystem permits.

In a clean task checkout, with access to the v1.1 release data, read access to
`AgentsLastExam/ale-tasks-152` releases, and the reference archive password in
`ALE_REFERENCE_ARCHIVE_PASSWORD`, run:

```sh
uv run --no-project --with py7zr==1.0.0 python image/materialize_assets.py
docker build image
docker build verify
```

`ALE_V11_PYTHON_RUNTIME_ARCHIVE` may point to a local copy of the same archive;
the materializer checks its hash before use. The verifier's private reference
remains outside the solver image. The historical-solution oracle runs the public
case and the protected evaluator's hidden cases; it is not a fresh agent run.
The compact and previous runtime files, modes, paths and interpreter settings
matched on a hosted runner; untouched and oracle scored 0 and 1. Full-resource
and fresh same-agent comparisons remain. See `README.source.md` for the
experimental, separately built Python alternative.
