FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# The scorer reads the cohort and computes the Judge's facts with the solver's pinned NumPy and
# pandas (input/runtime_env/uv.lock), installed into the base's Python 3.12 beside orbit_verify.
RUN python3 -m pip install --no-cache-dir \
        numpy==2.2.6 pandas==2.2.3 python-dateutil==2.9.0.post0 pytz==2026.1.post1 six==1.17.0 \
        tzdata==2026.1 \
    && python3 -c 'import numpy, pandas; print("numpy", numpy.__version__, "pandas", pandas.__version__)'
