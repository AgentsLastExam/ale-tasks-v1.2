# Cell translocation image

The task-local Dockerfile builds CellProfiler 4.2.8 from public archives pinned
by SHA-256. It downloads and removes those archives within build layers. The
task-specific asset draft therefore contains only its 57 release files and
eight isolated verifier and oracle references. The CUA Python environment now
reuses the hash-locked `python-dateutil` and `six` wheels from the CellProfiler
lock; its NumPy, pandas, Pillow and Python downloads are not yet hash locked.
The five pinned package versions were installed and dependency-checked outside a
container with Python 3.14.3 and uv 0.11.3. This does not verify the unpinned
wheel hashes or replace a full image build and replay. The offline probe in
`test-cua-wheel-lock.py` verifies the two locked wheels; `--full-stack` also
checks the remaining packages when a populated uv cache is provided with
`--uv-cache-dir`.

The promoted direct-fetch recipe reproduced all 26 well summaries, the final
dose answer and the score from the historical VM analysis. It also passed ALE
untouched/oracle validation 0/1 on a 2-CPU, 8-GiB hosted runner. Full-resource
and fresh same-model comparisons remain. The oracle copies the reference to
exercise scoring; it does not independently perform the analysis.

For reconstruction from the v1.1 release, run `materialize_assets.py` from a
clean task copy with `py7zr==1.0.0`, `gcloud` authenticated for the release
bucket, and the reference archive password in `ALE_REFERENCE_ARCHIVE_PASSWORD`.
The script refuses to overwrite existing assets and checks the release files,
reference archive and extracted references against their pinned hashes. The
references remain separate from solver-visible assets.
