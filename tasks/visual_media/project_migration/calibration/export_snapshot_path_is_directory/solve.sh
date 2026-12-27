#!/usr/bin/env bash
# Calibration case export_snapshot_path_is_directory: oracle.py solution migrates the project, then a
# directory EvaluatorRender.ardour (the name of the verifier's export snapshot) is added to it.
set -euo pipefail
here=$(cd "$(dirname "$0")" && pwd)
python3 "$here/oracle.py" solution
folder=/media/user/data/agenthle/visual_media/project_migration/celeste_symphonic_suite/output/migrated_project/EvaluatorRender.ardour
mkdir -p "$folder"
printf 'a directory at the name of the verifier export snapshot\n' > "$folder/notes.txt"
