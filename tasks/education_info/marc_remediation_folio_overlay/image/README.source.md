# Experimental Python source build

`image/Dockerfile.source` and `verify/Dockerfile.source` are an unqualified
alternative to the VM-derived Python archive used by the default Dockerfiles.
They build Python 3.12.13 from the SHA-256-pinned official source release in a
separate build stage. The final images do not retain the compiler or source
archive. Both recipes use the same Python build and install it separately from
the ALE runtime.

In a clean Task copy with `gcloud` access to the release objects and
`ALE_REFERENCE_ARCHIVE_PASSWORD` set, stage task and evaluator data without the
VM runtime archive:

```bash
uv run --no-project --with py7zr==1.0.0 python image/materialize_assets.py --source-runtime
```

For an isolated qualification copy, replace each stage's `Dockerfile` with its
corresponding `Dockerfile.source`, then run `ale lint` and `ale validate` on
that copy. A staged copy with both source recipes passed ALE lint; it has not
yet been built or validated. The protected evaluator remains in verifier assets, never the solver
image. The historical solution fixture in the oracle exercises both hidden
cases, but does not replace a fresh agent comparison.

The upstream build has the same Python version but is not the original
deadsnakes binary: packaging patches, configuration, library versions, paths,
and installed modules can differ. A full image build, hidden-case evaluation,
comparison with the original VM runtime and a fresh same-agent run remain
necessary before switching the default Dockerfiles.
