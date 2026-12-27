#!/usr/bin/env bash
# Runs the task's Python 3.12 (also `python` and `python3`), which has the pinned packages of the
# task's lock installed: NumPy 2.1.3, pandas 2.2.3, SciPy 1.15.3, statsmodels 0.14.4, patsy 1.0.2.
# Arguments go to Python as given, except that a leading `python` or `python3` is dropped, so
# `python_with_task_deps.sh script.py` and `python_with_task_deps.sh python script.py` both work.
case "${1-}" in
  python | python3) shift ;;
esac
exec /opt/python/bin/python3 "$@"
