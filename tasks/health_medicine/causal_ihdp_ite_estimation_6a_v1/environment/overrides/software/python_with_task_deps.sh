#!/bin/bash
# Runs the task's Python 3.12 (also `python` and `python3`), which has the pinned scientific
# stack of input/runtime_env/requirements.txt installed: NumPy 1.26.4, pandas 2.2.3,
# SciPy 1.12.0, scikit-learn 1.4.2 and joblib 1.5.3.
exec /opt/python/bin/python3 "$@"
