# Experimental R source build

`Dockerfile.source` is an unqualified alternative to the VM-derived R runtime
in `Dockerfile`. The source lock covers the original R 4.5.3 runtime's 15
recommended and 16 site packages, in dependency order. Their versions were
read from package metadata checked against the frozen VM file manifest. Each
source archive and the R base package have a pinned SHA-256. Rebuilding the
same versions does not establish byte or numerical equivalence with the VM.

In a clean Task copy, with access to the v1.1 GCS assets and the reference
archive password in `ALE_REFERENCE_ARCHIVE_PASSWORD`, run:

```bash
uv run --no-project --with py7zr==1.0.0 python image/materialize_assets.py --source-runtime
docker build -f image/Dockerfile.source image
```

`ALE_V11_MASK_PACKAGE_DIR` can name a partial cache of the locked R source
archives. Present archives are hash checked and hard linked where possible;
missing archives are downloaded, and corrupt cached archives fail the build.
Input, verifier and oracle assets remain separated. The multi-stage recipe
keeps the compiler and source archives out of the final image. Both runtime
stages install the same pinned R base with `install-source-r-runtime.sh`; the
final stage starts directly from ALE's base image. Its complete
image build, original analysis replay, ALE validation and fresh same-agent
comparison are still required before replacing `Dockerfile`.
