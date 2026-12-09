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

# The task's own runtime, input/runtime_env/uv.lock, in the system Python.
COPY runtime-requirements.txt /tmp/runtime-requirements.txt
RUN python -m pip install --no-cache-dir --no-deps -r /tmp/runtime-requirements.txt \
    && rm /tmp/runtime-requirements.txt \
    && python -c 'import growthbook, pandas, scipy, statsmodels, yaml'

# The v1.1 task directory: input/ from the v1.1 data release, owned by the agent. v1.1's
# software/README.md, an authoring note that told the agent not to use installed packages,
# is left out: the instruction does not mention it and the runtime above is installed.
ARG BASE=/media/user/data/agenthle/business_finance/digital_marketing_ab_test_analysis_1/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
RUN install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/business_finance \
        /media/user/data/agenthle/business_finance/digital_marketing_ab_test_analysis_1
