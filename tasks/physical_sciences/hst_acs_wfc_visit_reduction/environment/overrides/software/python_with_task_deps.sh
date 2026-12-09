#!/usr/bin/env bash
# The task's Python: the system Python 3.12, which has the runtime's packages preinstalled
# (NumPy 2.4.4, SciPy 1.17.1, Astropy 7.2.0, Photutils 3.0.0). v1.1's wrapper built a uv
# environment from input/runtime_env on first use, which needed the network.
exec python "$@"
