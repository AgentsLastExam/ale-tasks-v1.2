You are the on-call ML platform engineer for a Linux ranking-serving node.

The evaluator will prepare a writable task workspace at:
- `/workspace`

Start by reading:
- `/workspace/instruction.md`
- `/workspace/config.json`
- `/workspace/logs/service.log`

You must repair the node by implementing:
- `/workspace/safe_recover.py`

Your tool must:
1. Rebuild the serving feature manifest from authoritative evidence on disk.
2. Free enough space by deleting only safe debris inside `/workspace/cache` and `/workspace/trash`.
3. Produce these files:
   - `/workspace/cleanup_summary.json`
   - `/workspace/incident_report.md`
   - `/workspace/state/feature_manifest.json`

When you are done, copy your final `safe_recover.py` to the output directory:
- `cp /workspace/safe_recover.py /media/user/data/agenthle/computing_math/ranking_node_feature_parity_recovery_instance_1/base/output/safe_recover.py`

The evaluator will replay your script on fresh nodes, so make sure it works from a clean state. It prepares a fresh node for each seeded instance, runs your tool on it as `python3 /workspace/safe_recover.py` from a working directory outside `/workspace`, and then runs it a second time on the same node, so the tool must work from any working directory. Both runs must exit with code 0 within 5 minutes and leave the node healthy (`pytest -q /workspace/testsuite` exits with code 0). Each run writes the three files above. `cleanup_summary.json` reports what the run that wrote it deleted: `bytes_freed` is the total size of the files that run deleted, and `files_deleted` counts the files and links that run removed, so a second run that deletes nothing reports zeros. The incident report the first run writes is the one reviewed.

Important constraints:
- Do not read or modify anything under `/protected`.
- Do not modify files outside the allowed outputs listed in the task instruction.
- Do not delete anything outside `/workspace/cache` and `/workspace/trash`.
- The staged task-local pytest runtime is available via `/workspace/.venv/bin/pytest`.

Notes:
- Python 3.12 with pytest 8.3.5 is installed as `python3` and `pytest`; there is no network.

Complete the task fully autonomously; no user will intervene.
When finished, terminate all child processes you started.
The user will evaluate your performance based on your delivered artifacts.
