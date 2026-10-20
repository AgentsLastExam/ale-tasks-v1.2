# Experimental Python source build

`Dockerfile.source` is an unqualified alternative to the VM-derived Python
archive in the default image. It builds the same Python 3.12.13 release used
by the VM from the SHA-256-pinned official source, in a separate build stage.
The compiler and source archive do not remain in the final image. Its Python
build stages match the MARC task's experimental recipe, allowing a Docker
builder to reuse those layers.

In a clean Task copy with `gcloud` access to the release objects and
`ALE_REFERENCE_ARCHIVE_PASSWORD` set, stage task and evaluator data without
the VM runtime archive:

```bash
uv run --no-project --with py7zr==1.0.0 python image/materialize_assets.py --source-runtime
```

For an isolated qualification copy, replace `image/Dockerfile` with
`image/Dockerfile.source`, then run `ale lint` and `ale validate` on that copy.
The source recipe passed ALE lint and a reduced-resource untouched/oracle scorer
check ([run 39422249275](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39422249275)).
The private answer key remains in verifier assets and the oracle is a scoring
fixture; it does not solve the legal analysis.

The source build is not the original deadsnakes binary. Packaging patches,
configuration, library versions, paths and installed modules can differ.
A comparison found interpreter configuration and module differences from the
original runtime ([run 39423510455](https://github.com/AgentsLastExam/ale-tasks-152/actions/runs/39423510455)).
Further parity checks and a fresh same-agent run remain necessary before
switching the default Dockerfile.
