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

# The task's own runtime, input/runtime_env/uv.lock: NumPy and SciPy at the locked versions.
RUN python -m pip install --no-cache-dir numpy==1.26.4 scipy==1.12.0

# The v1.1 task directory: input/ from the v1.1 data release, owned by the agent, with the
# files this rebuild corrects (overrides/). software/python.sh runs the runtime above
# directly: v1.1's wrapper built it with uv on first use, which needs the network.
ARG BASE=/media/user/data/agenthle/business_finance/american_option_pricing_ls/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/business_finance \
        /media/user/data/agenthle/business_finance/american_option_pricing_ls ${BASE} ${BASE}/software
