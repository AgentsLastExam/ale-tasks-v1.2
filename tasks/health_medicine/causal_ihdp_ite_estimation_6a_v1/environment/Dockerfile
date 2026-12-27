FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# ---- common tools: identical in every v1.1 Linux Task, so Docker builds them once ----
# One Python for the agent: python, python3 and pip are the base's /opt/python 3.12.
# /usr/local goes back to root: the base leaves it to the agent account, and root's PATH
# finds python3 there (AgentsLastExam/ale#135).
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        file unzip zip p7zip-full xz-utils bzip2 jq bc ripgrep tree sqlite3 poppler-utils \
        xdotool wmctrl xxd time \
    && rm -rf /var/lib/apt/lists/* \
    && ln -s /opt/python/bin/python3 /usr/local/bin/python \
    && ln -s /opt/python/bin/pip3 /usr/local/bin/pip \
    && chown -R root:root /usr/local
# ---- end of the common tools ----


# column (bsdextrautils), which v1.1's VM had and two of its configurations used to view the CSVs.
RUN apt-get update \
    && apt-get install -y --no-install-recommends bsdextrautils \
    && rm -rf /var/lib/apt/lists/*

# The task's runtime in the system Python: every package of v1.1's input/runtime_env/uv.lock at
# its locked version (all have CPython 3.12 wheels). v1.1's software/python_with_task_deps.sh
# built a Python 3.10 venv of the same lock with uv from cp310 wheels; it now runs this Python.
RUN python -m pip install --no-cache-dir \
        numpy==1.26.4 pandas==2.2.3 scipy==1.12.0 scikit-learn==1.4.2 joblib==1.5.3 \
        threadpoolctl==3.6.0 python-dateutil==2.9.0.post0 pytz==2026.1.post1 tzdata==2026.1 \
        six==1.17.0 \
    && python -m pip check

# Numerical libraries and joblib's process pools use the 4 CPUs the Task declares, not the
# Host's cores that os.cpu_count() reports.
ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 LOKY_MAX_CPU_COUNT=4

# The verifier runs on this image and runs the submitted output/predict.sh as this account.
RUN useradd --system --user-group --no-create-home --home-dir /nonexistent \
        --shell /usr/sbin/nologin predictor

# The v1.1 task directory: input/ from the v1.1 data release (assets/, without runtime_env's
# Python 3.10 wheelhouse, uv.lock and pyproject.toml), the corrected task_brief.md,
# task_readme.md and feature_schema.json and the rewritten software/python_with_task_deps.sh
# (overrides/), and an empty output/. Owned by the agent; directories and the wrapper 0755,
# files 0644.
ARG BASE=/media/user/data/agenthle/health_medicine/causal_ihdp_ite_estimation_6a_v1/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN printf '%s\n' \
        "9d075b630f2f77935d5253a3044186453ef5d32a26917ec12a4c88befd131cb0  ${BASE}/input/train.csv" \
        "4a8459c9b9c81a63b74588948e838569c39afaedc69f68ad3890fdf701aec314  ${BASE}/input/dummy_test/test.csv" \
        "7b33b4e32836af9f9ecd15d63633cae897b347a6552242d3e0d4e6d927dce713  ${BASE}/input/runtime_env/requirements.txt" \
        | sha256sum -c - \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/health_medicine \
        /media/user/data/agenthle/health_medicine/causal_ihdp_ite_estimation_6a_v1 ${BASE} \
    && chmod 0755 /media/user /media/user/data /media/user/data/agenthle \
        /media/user/data/agenthle/health_medicine \
        /media/user/data/agenthle/health_medicine/causal_ihdp_ite_estimation_6a_v1 \
    && find ${BASE} -type d -exec chmod 0755 {} + \
    && find ${BASE} -type f -exec chmod 0644 {} + \
    && chmod 0755 ${BASE}/software/python_with_task_deps.sh

# Build check, as the agent with a scratch HOME: the packages import at their versions through
# python3 and the wrapper, joblib runs a 4-worker process pool, and a T-learner fitted on one
# replication of train.csv predicts the dummy test.
COPY smoke_test.sh /tmp/smoke_test.sh
RUN smoke=$(mktemp -d) && chown user:user "$smoke" \
    && runuser -u user -- env HOME="$smoke" bash /tmp/smoke_test.sh ${BASE} \
    && rm -rf "$smoke" /tmp/smoke_test.sh \
    && find ${BASE} -name __pycache__ -prune -exec rm -rf {} + \
    && test -z "$(find /home/user ! -user user)"
