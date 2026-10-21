# ETL: SQLite WAL and selected-artifact capture

The frozen v1.1 ETL evaluator reads the three required output files as bytes
and writes them into a new temporary candidate directory before scoring. The
ALE wrapper runs the unchanged scorer on the restored output directory. A
live SQLite write-ahead log matters if the scorer is invoked directly on the
original directory: SQLite reads `warehouse.db-wal` when present, whereas a
copy containing only `warehouse.db` sees only the main database.

A low-I/O local probe used the protected reference database and both reference
JSON files, checking their hashes against the task manifest. A temporary copy
was opened in WAL mode and changed in an open transaction so that the committed
WAL doubled transaction totals while the main database was still unchanged.
The real frozen `evaluate` scored its file-only copy **1.0**; direct scoring
of the live output directory with the WAL scored **0.5**. The scorer bytes in
the frozen commit and task are identical.

The task's ALE manifest selects exactly the database and two JSON files.
Using the ALE filtered artifact collector and restore with a local sandbox
substitute captured exactly those three files and excluded the WAL and SHM;
the current ALE verifier then scored **1.0**, equal to the original frozen
entrypoint. Therefore the direct-call difference is real but is not a defect
shown in this selected-file separate-verifier path. In particular, the WAL
must not be added to the task's selected artifacts merely to make SQLite see
its committed contents; that would change the original scoring behavior.

## Reproduce

```bash
ASSET_ROOT=/home/weichen/ale-overall/ale-worktrees/v11-tasks/.ale-cache/v11-etl-reconstructed/tasks/computing_math/data_pipeline_etl_instance_1
/home/weichen/ale-overall/ale-worktrees/v11-excluded-missing-root/.venv/bin/python \
  migration/v1.1/historical-artifact-probes/etl_sqlite_wal_capture_probe.py \
  --asset-root "$ASSET_ROOT" \
  --source /home/weichen/ale-overall/ale-worktrees/pr-92-v1.1-qemu \
  --scratch-dir /tmp
```

The probe uses a local test double for sandbox transfer and a real version of
the filtered collector; it does not launch Docker, a VM, or a model. It covers
one live-WAL example and does not prove all race, SQLite journal, hard-link or
artifact permission cases. The historical agent's separate replay and the
existing 13-case capture probe are documented in the migration summary; this
case is not another same-agent run. The reconstructed task environment's
frozen `uv.lock` and Python 3.11.15 helper were previously tested offline, but
this probe does not rebuild or revalidate that image.
