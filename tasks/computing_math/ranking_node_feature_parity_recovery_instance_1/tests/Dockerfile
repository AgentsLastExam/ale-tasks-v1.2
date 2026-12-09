FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# ---- common tools: identical in every v1.1 Linux Task, so Docker builds them once ----
# One Python for the agent: python, python3 and pip are the base's /opt/python 3.12.
# /usr/local goes back to root: the base leaves it to the agent account, and root's PATH
# finds python3 there (AgentsLastExam/ale#135).
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        file unzip zip p7zip-full xz-utils bzip2 jq bc ripgrep tree sqlite3 poppler-utils \
        xdotool wmctrl \
    && rm -rf /var/lib/apt/lists/* \
    && ln -s /opt/python/bin/python3 /usr/local/bin/python \
    && ln -s /opt/python/bin/pip3 /usr/local/bin/pip \
    && chown -R root:root /usr/local
# ---- end of the common tools ----

# The task's runtime: v1.1's uv lock (input/runtime_env) pinned pytest 8.3.5 with pluggy 1.6.0,
# iniconfig 2.3.0 and packaging 26.0; here they are in the system Python, with pytest on PATH
# because the instruction runs `pytest -q /workspace/testsuite`. environment/Dockerfile has the
# same lines.
RUN python -m pip install --no-cache-dir pytest==8.3.5 pluggy==1.6.0 iniconfig==2.3.0 packaging==26.0 \
    && ln -s /opt/python/bin/pytest /usr/local/bin/pytest \
    && python -c "import pytest"

# The node operator account the candidate tool runs as: unprivileged, the owner of each fresh
# /workspace, and nothing else (verify.py gives it a fresh home per node).
RUN useradd --uid 2001 --user-group --no-create-home --home-dir /home/nodeop --shell /bin/bash nodeop
