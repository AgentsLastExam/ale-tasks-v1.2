# Yeast colony detection image

The task-local Dockerfile builds CellProfiler 4.2.8 using public archives pinned
by SHA-256. It downloads and removes the archives within build layers, so the
task's private asset draft only needs its three release files and separate
verifier and oracle reference copies. Some CUA and system-Python transitive
downloads are not yet fully hash locked.

An earlier direct-fetch recipe reproduced the historical VM agent's 57 colonies,
threshold counts and score, and passed ALE untouched/oracle validation 0/1 on a
2-CPU, 8-GiB hosted runner. The current recipe adds transient-download retries;
it still needs its own hosted validation, full-resource and fresh same-model
comparison. The oracle copies reference measurements to exercise scoring and
does not independently perform colony detection.

For reconstruction from the v1.1 release, run `materialize_assets.py` from a
clean task copy with `py7zr==1.0.0`, `gcloud` authenticated for the release
bucket, and the reference archive password in `ALE_REFERENCE_ARCHIVE_PASSWORD`.
The script refuses to overwrite existing assets and checks the release files,
reference archive and extracted reference against their pinned hashes. The
reference remains separate from solver-visible assets.
