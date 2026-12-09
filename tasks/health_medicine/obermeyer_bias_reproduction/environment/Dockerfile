FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# ---- common tools: identical in every v1.1 Linux Task, so Docker builds them once ----
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        file unzip zip p7zip-full xz-utils bzip2 jq bc ripgrep tree sqlite3 poppler-utils \
        xdotool wmctrl xxd time \
    && rm -rf /var/lib/apt/lists/* \
    && ln -s /opt/python/bin/python3 /usr/local/bin/python \
    && ln -s /opt/python/bin/pip3 /usr/local/bin/pip \
    && chown -R root:root /usr/local
# ---- end of the common tools ----

# The task's runtime in the system Python: input/runtime_env/uv.lock (NumPy 2.2.6, pandas 2.2.3 and
# their dependencies), which v1.1's wrapper installed with uv over the network, plus what v1.1's VM
# had in its system Python and its runs imported: SciPy 1.15.3, scikit-learn 1.7.2, statsmodels
# 0.14.6 with patsy 1.0.2, Matplotlib 3.10.9 (their dependencies at versions with Python 3.12 wheels).
RUN python -m pip install --no-cache-dir \
        numpy==2.2.6 pandas==2.2.3 python-dateutil==2.9.0.post0 pytz==2026.1.post1 six==1.17.0 tzdata==2026.1 \
        scipy==1.15.3 scikit-learn==1.7.2 joblib==1.5.3 threadpoolctl==3.6.0 \
        statsmodels==0.14.6 patsy==1.0.2 packaging==26.2 \
        matplotlib==3.10.9 contourpy==1.3.2 cycler==0.12.1 fonttools==4.62.1 kiwisolver==1.5.0 \
        pillow==12.2.0 pyparsing==3.3.2 \
    && python -m pip check

# Thread pools follow the Sandbox's 4 CPUs (os.cpu_count() reports the host's).
ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 LOKY_MAX_CPU_COUNT=4

# The v1.1 task directory, owned by the agent: runtime_env/ from the v1.1 release; analysis_data.csv,
# v1.1's cohort with a split column after patient_id and the held-out half's year-t outcomes blank
# (assets/base, made from the v1.1 release by the build's make_layouts.py, seed 20261126); and
# task_instructions.md and dummy_test.csv (overrides/, patient_id and split added). v1.1's
# software/ wrapper (uv run, which needs the network) and reference.7z are left out. Every input
# gets one modification time, so no file stands out as rewritten.
ARG BASE=/media/user/data/agenthle/health_medicine/obermeyer_bias_reproduction/base
COPY assets/base/input/ ${BASE}/input/
COPY overrides/input/ ${BASE}/input/
RUN install -d -o user -g user -m 0755 ${BASE}/output \
    && chmod -R u=rwX,go=rX ${BASE}/input \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/health_medicine \
        /media/user/data/agenthle/health_medicine/obermeyer_bias_reproduction ${BASE} \
    && chown -R user:user ${BASE}/input \
    && find ${BASE}/input -exec touch -h -d @1767225600 {} + \
    && test "$(find ${BASE}/input -printf '%T@\n' | sort -u)" = "1767225600.0000000000"

COPY smoke_test.py /tmp/smoke_test.py
RUN su user -s /bin/bash -c "mkdir -p /tmp/smoke-home && cd /tmp && HOME=/tmp/smoke-home MPLCONFIGDIR=/tmp/smoke-home/mpl python3 /tmp/smoke_test.py ${BASE}" \
    && rm -rf /tmp/smoke_test.py /tmp/smoke-home \
    && test -z "$(find /home/user ! -user user)"
