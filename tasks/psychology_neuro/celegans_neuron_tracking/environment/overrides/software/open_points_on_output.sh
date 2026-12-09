#!/usr/bin/env bash
# Copies input/137.h5 to output/137.h5 unless it is already there, then opens the POINTS GUI on
# the output file on the desktop. Works from any directory.
set -euo pipefail
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TASK_ROOT="$(cd "${SCRIPT_DIR}/.." && pwd)"
INPUT_FILE="${TASK_ROOT}/input/137.h5"
OUTPUT_FILE="${TASK_ROOT}/output/137.h5"
mkdir -p "${TASK_ROOT}/output"
if [[ ! -f "${OUTPUT_FILE}" ]]; then
  cp -p "${INPUT_FILE}" "${OUTPUT_FILE}"
fi
export DISPLAY="${DISPLAY:-:1}"
# POINTS loads its window icon relative to its own directory.
cd "${SCRIPT_DIR}/POINTS"
exec "${SCRIPT_DIR}/python_with_task_deps.sh" launch_gui.py "${OUTPUT_FILE}" \
  --settings_file_path "${SCRIPT_DIR}/POINTS/src/settings.txt"
