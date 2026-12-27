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

# The task's runtime (v1.1's input/runtime_env locked torch 2.5.1 and safetensors 0.7.0) in the
# system Python, CPU-only, with the NumPy and packaging that safetensors' torch export needs.
# tests/Dockerfile has the same lines.
RUN python -m pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.5.1+cpu \
    && python -m pip install --no-cache-dir safetensors==0.7.0 numpy==2.5.4 packaging==26.3 \
    && python -c "import torch, safetensors.torch, numpy, packaging"

# The v1.1 task directory: input/ from the v1.1 data release, owned by the agent, with this
# rebuild's corrections (overrides/). The checkpoint shards are regenerated: v1.1's hidden
# checkpoint was the seed-42 initialization of the visible model, so it could be rebuilt
# without reading the shards. runtime_env/ and software/ described a uv environment that
# needs the network and are left out.
ARG BASE=/media/user/data/agenthle/computing_math/mp_checkpoint_consolidation_v2/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/computing_math \
        /media/user/data/agenthle/computing_math/mp_checkpoint_consolidation_v2 ${BASE}
