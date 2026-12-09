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

RUN python -m pip install --no-cache-dir \
        numpy==2.5.4 scipy==1.18.1 pandas==3.1.1 matplotlib==3.11.2 openpyxl==3.1.5 pyyaml==6.0.3

# The Task's packages: cvxpy with its solvers (v1.1's runtime_env/pyproject.toml declared cvxpy;
# v1.1's default Python lacked it and SciPy) and scikit-learn (v1.1's system Python had it; six
# v1.1 runs fitted exploratory models with it). The verifier runs on this image, so the replayed
# controller sees exactly these versions.
RUN python -m pip install --no-cache-dir \
        cvxpy==1.9.3 clarabel==0.11.1 osqp==1.1.3 scs==3.3.2 highspy==1.16.0 \
        scikit-learn==1.9.1 \
        sparsediffpy==0.6.1 qdldl==0.1.9.post1 cffi==2.1.1 pycparser==3.12 jinja2==3.1.6 \
        markupsafe==3.0.4 setuptools==84.2.1 joblib==1.6.0 threadpoolctl==3.8.0 narwhals==2.29.0 \
    && python -m pip check

# EnergyPlus 22.1.0, which the instruction names and v1.1's VM had at this path; 18 v1.1 runs ran
# the IDF with it. energyplus, ExpandObjects and ReadVarsESO are on the agent's PATH.
ARG EPLUS_URL=https://github.com/NREL/EnergyPlus/releases/download/v22.1.0/EnergyPlus-22.1.0-ed759b17ee-Linux-Ubuntu20.04-x86_64.tar.gz
ARG EPLUS_SHA256=b8f0a446e1fb55791e113981a3524d70bf4046a49c8ae3b68c193677fd773a8b
RUN curl -fsSL -o /tmp/energyplus.tar.gz "$EPLUS_URL" \
    && echo "$EPLUS_SHA256  /tmp/energyplus.tar.gz" | sha256sum -c - \
    && mkdir -p /opt/energyplus-22.1.0 \
    && tar -xzf /tmp/energyplus.tar.gz -C /opt/energyplus-22.1.0 --strip-components=1 --no-same-owner \
    && rm /tmp/energyplus.tar.gz \
    && chown -R root:root /opt/energyplus-22.1.0 && chmod -R go-w /opt/energyplus-22.1.0 \
    && ln -s /opt/energyplus-22.1.0/energyplus /usr/local/bin/energyplus \
    && ln -s /opt/energyplus-22.1.0/ExpandObjects /usr/local/bin/ExpandObjects \
    && ln -s /opt/energyplus-22.1.0/PostProcess/ReadVarsESO /usr/local/bin/ReadVarsESO

# Numerical libraries use the 4 CPUs the Task declares, not the host's cores.
ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 NUMEXPR_NUM_THREADS=4 \
    NUMEXPR_MAX_THREADS=4 LOKY_MAX_CPU_COUNT=4

# The verifier, which runs on this image, replays the submitted controller as this account. Its
# uid is fixed and far from the usual system and user ranges: the replay limits the account's
# processes (RLIMIT_NPROC), which the kernel counts per uid across a container's user namespace,
# and without user-namespace remapping that is the host's.
RUN groupadd --system --gid 61872 controller \
    && useradd --system --uid 61872 --gid 61872 --no-create-home --home-dir /nonexistent \
        --shell /usr/sbin/nologin controller

# The v1.1 task directory: input/ from the v1.1 data release (assets/) with canonical_baseline.csv
# cut to July 1-25 (its first 2400 rows; July 26-28 are the verifier's), the rebuilt driver,
# task_spec.json and software/README.md (overrides/), and an empty output/. v1.1's
# runtime_env/pyproject.toml described a uv environment and is left out. Owned by the agent,
# directories 0755 and files 0644.
ARG BASE=/media/user/data/agenthle/engineering/mpc_control_building_v1/base
COPY --chown=user:user assets/base/ ${BASE}/
COPY --chown=user:user overrides/ ${BASE}/
RUN rm -rf ${BASE}/input/runtime_env \
    && echo "1ff53998a3980dbcef0aa939c94ce9373b1ba263817fa2d6a7cf0594c3691514  ${BASE}/input/canonical_baseline.csv" | sha256sum -c - \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/engineering \
        /media/user/data/agenthle/engineering/mpc_control_building_v1 ${BASE} \
    && find ${BASE} -type d -exec chmod 0755 {} + \
    && find ${BASE} -type f -exec chmod 0644 {} +

# Build check, as the agent with a scratch HOME: the packages import at their versions, cvxpy
# solves with each bundled solver, the driver runs on the staged trace (development day July 25)
# with a thermostat controller, and EnergyPlus runs the IDF to "EnergyPlus Completed Successfully"
# and ReadVarsESO converts its output.
COPY smoke_test.sh /tmp/smoke_test.sh
RUN smoke=$(mktemp -d) && chown user:user "$smoke" \
    && runuser -u user -- env HOME="$smoke" bash /tmp/smoke_test.sh ${BASE} "$smoke" \
    && rm -rf "$smoke" /tmp/smoke_test.sh
