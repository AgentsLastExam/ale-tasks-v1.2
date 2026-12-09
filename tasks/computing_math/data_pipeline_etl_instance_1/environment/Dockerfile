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

# The Task's own runtime: v1.1's input/runtime_env/uv.lock for Python 3.12 (pandas 2.2.3,
# numpy 2.4.4 and their dependencies) in the system Python, where v1.1's wrapper had uv build
# it over the network. No uv: offline, `uv run` would only fail.
RUN python -m pip install --no-cache-dir \
        pandas==2.2.3 numpy==2.4.4 python-dateutil==2.9.0.post0 pytz==2026.1.post1 six==1.17.0 \
        tzdata==2026.1

# column (bsdextrautils), through which two v1.1 runs viewed the product TSV.
RUN apt-get update \
    && apt-get install -y --no-install-recommends bsdextrautils=2.37.2-4ubuntu3.6 \
    && rm -rf /var/lib/apt/lists/*

# The v1.1 task directory: input/ from the v1.1 data release, owned by the agent, with this
# rebuild's task_prompt.md, output_contract.json, target_schema_spec.json, the correction feed
# raw_corrections/transaction_corrections.csv and software/ (overrides/), directories 0755, files
# 0644, the wrapper 0755. output/ is empty: v1.1's output/_runtime scratch is gone with uv. The
# encrypted reference is not staged. Every path carries one mtime, so file times do not tell the
# added and rewritten inputs from v1.1's.
ARG BASE=/media/user/data/agenthle/computing_math/data_pipeline_etl_instance_1/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN chmod -R u=rwX,go=rX ${BASE} \
    && chmod 0755 ${BASE}/software/python_etl_env.sh \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/computing_math \
        /media/user/data/agenthle/computing_math/data_pipeline_etl_instance_1 ${BASE} \
    && find ${BASE} -exec touch -h -d @1793059200 {} +

# Smoke test as the agent, with a scratch HOME: versions, the wrapper, pandas reading every
# input, a SQLite round trip through the sqlite3 CLI and the task directory's single mtime;
# nothing is left in /home/user.
COPY smoke_test.sh /tmp/smoke_test.sh
RUN runuser -u user -- env HOME=/tmp/smoke-home bash /tmp/smoke_test.sh ${BASE} \
    && rm -rf /tmp/smoke_test.sh /tmp/smoke-home \
    && test -z "$(find /home/user ! -user user)"
