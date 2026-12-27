#!/usr/bin/env bash
# Agent-facing wrapper for the pinned rtplan-matrad environment (/opt/rtplan-matrad: GNU Octave
# 6.4.0 and Python 3.10 with the QA packages) and the matRad checkout (/opt/matrad-c014dc82).
# Usage:
#   software/run_matrad.sh                 # interactive octave shell with matRad on path
#   software/run_matrad.sh --eval 'stmt'   # run Octave statement non-interactively
#   software/run_matrad.sh path/to/script.m
#   software/run_matrad.sh python ...      # the environment's Python (also plain `python3`)
set -euo pipefail

ENV_PREFIX="/opt/rtplan-matrad"
MATRAD_PREFIX="/opt/matrad-c014dc82"

if [ "${1:-}" = "python" ] || [ "${1:-}" = "--python" ]; then
  shift
  exec "${ENV_PREFIX}/bin/python" "$@"
fi

# What activating the environment sets for Octave, and its programs (gnuplot, gs) first on PATH.
export OCTAVE_HOME="${ENV_PREFIX}" GSETTINGS_SCHEMA_DIR="${ENV_PREFIX}/share/glib-2.0/schemas"
export PATH="${ENV_PREFIX}/bin:${PATH}"
# No window system: with the desktop's DISPLAY set, this Octave build aborts with "stack
# smashing detected" as soon as a Qt window opens (matRad's dose calculation opens a waitbar).
# Octave then uses gnuplot for figures, as it does without a DISPLAY, and print() still writes
# PNG/PDF files; Qt, should anything start it, is drawn offscreen.
export QT_QPA_PLATFORM=offscreen

OCTAVE_ARGS=("--no-gui" "--no-window-system" "--path" "${MATRAD_PREFIX}")
if [ "${1:-}" = "--eval" ]; then
  OCTAVE_ARGS+=("--eval" "${2:?usage: run_matrad.sh --eval 'statement'}")
  shift 2 || true
elif [ "${1:-}" = "--script" ] || [[ "${1:-}" == *.m ]]; then
  if [ "${1:-}" = "--script" ]; then shift; fi
  OCTAVE_ARGS+=("$1")
  shift || true
fi

exec "${ENV_PREFIX}/bin/octave" "${OCTAVE_ARGS[@]}" "$@"
