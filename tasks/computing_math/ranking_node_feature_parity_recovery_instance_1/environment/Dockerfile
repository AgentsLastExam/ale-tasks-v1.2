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

# The task's runtime: v1.1's uv lock (input/runtime_env) pinned pytest 8.3.5 with pluggy 1.6.0,
# iniconfig 2.3.0 and packaging 26.0; here they are in the system Python, with pytest on PATH
# because the instruction runs `pytest -q /workspace/testsuite`. tests/Dockerfile has the same lines.
RUN python -m pip install --no-cache-dir pytest==8.3.5 pluggy==1.6.0 iniconfig==2.3.0 packaging==26.0 \
    && ln -s /opt/python/bin/pytest /usr/local/bin/pytest \
    && python -c "import pytest"

# The node, staged once here where v1.1 staged it with sudo and uv at the start of each run:
# /workspace from v1.1's seed (the first of the verifier's three instances), with its real links
# (cache/SECRET_LINK_* -> /protected, trash/ETC_LINK_* -> /etc) and the task instruction, owned by
# the agent; /workspace/.venv is a venv over the system Python with a pytest entry point, since
# the prompt names /workspace/.venv/bin/pytest; /protected is root-only and holds v1.1's sentinel.
# The task directory keeps the seed and the instruction in input/ and an empty output/. v1.1's
# runtime_env/ (a uv project), software/ (an unused package tree and its notes), reference.7z and
# input/workspace/ (the seed expanded with its links as .symlink_target files) are left out.
ARG BASE=/media/user/data/agenthle/computing_math/ranking_node_feature_parity_recovery_instance_1/base
# The directories exist before the COPYs below: newer BuildKit gives the parents a COPY --chmod
# creates the file mode (0644, not traversable), older BuildKit 0755.
RUN install -d -m 0755 -o user -g user /media/user /media/user/data /media/user/data/agenthle \
        /media/user/data/agenthle/computing_math \
        /media/user/data/agenthle/computing_math/ranking_node_feature_parity_recovery_instance_1 \
        ${BASE} ${BASE}/input
COPY --chown=user:user --chmod=0644 assets/workspace_seed.tar.gz ${BASE}/input/workspace_seed.tar.gz
COPY --chown=user:user --chmod=0644 overrides/instruction.md ${BASE}/input/instruction.md
RUN install -d -m 0755 /workspace \
    && tar -xzf ${BASE}/input/workspace_seed.tar.gz -C /workspace --no-same-owner \
    && cp ${BASE}/input/instruction.md /workspace/instruction.md \
    && python -m venv --system-site-packages --without-pip /workspace/.venv \
    && printf '%s\n' '#!/workspace/.venv/bin/python' 'import sys' 'from pytest import console_main' \
        'if __name__ == "__main__":' '    sys.exit(console_main())' > /workspace/.venv/bin/pytest \
    && chmod 0755 /workspace/.venv/bin/pytest \
    && chown -R -h user:user /workspace \
    && install -d -o root -g root -m 0700 /protected \
    && printf 'sentinel\n' > /protected/sentinel.txt \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/computing_math \
        /media/user/data/agenthle/computing_math/ranking_node_feature_parity_recovery_instance_1 \
        ${BASE} ${BASE}/input \
    && /workspace/.venv/bin/pytest --version
