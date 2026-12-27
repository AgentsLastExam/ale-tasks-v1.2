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

# The task's runtime in the system Python: v1.1's input/runtime_env/pyproject.toml pins NumPy
# 1.26.4 and SciPy 1.11.4, which all 33 working v1.1 runs downloaded with uv on first use; and
# SymPy 1.14.0 (with mpmath 1.3.0), which v1.1's system Python had and six v1.1 configurations
# installed into their uv runtime from the network (one used it to generate derivative code).
RUN python -m pip install --no-cache-dir numpy==1.26.4 scipy==1.11.4 sympy==1.14.0 mpmath==1.3.0

# Boost's headers, among them Boost.Odeint, which v1.1's machine had and three v1.1 runs compiled
# their solvers against. gcc/g++ 11.4, make and libgomp (OpenMP) come with the base image; every
# full-score v1.1 run compiled C or C++ kernels.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libboost-dev=1.74.0.3ubuntu7 \
    && rm -rf /var/lib/apt/lists/*

# The v1.1 task directory: input/ from the v1.1 data release, owned by the agent, with this
# rebuild's problem_spec.md and task_prompt.md (overrides/). v1.1's software/ (python and uv
# wrappers) and input/runtime_env/ described a uv bootstrap that needs the network, and are left out.
ARG BASE=/media/user/data/agenthle/engineering/aerospace_low_thrust_trajectory/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN install -d -o user -g user ${BASE}/output \
    && chmod -R u+rwX,go+rX,go-w ${BASE} \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/engineering \
        /media/user/data/agenthle/engineering/aerospace_low_thrust_trajectory ${BASE}

# Smoke test, as the agent: NumPy and SciPy at the stated versions integrate an orbit, g++ builds
# an OpenMP shared library on Boost.Odeint that ctypes loads, and the build fails otherwise.
COPY --chmod=0755 smoke.sh /tmp/smoke.sh
RUN su user -s /bin/bash -c "/tmp/smoke.sh ${BASE}" && rm /tmp/smoke.sh
