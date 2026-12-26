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

# The task's runtime in the system Python: v1.1's input/runtime_env/uv.lock (NumPy 1.26.4, SciPy
# 1.12.0, scikit-learn 1.5.2 and their locked dependencies), with pandas 2.2.3 for the lock's
# 2.0.3, which has no Python 3.12 wheel. v1.1's setup script built this with `uv sync` over the
# network for Python 3.10.
RUN python -m pip install --no-cache-dir \
        numpy==1.26.4 pandas==2.2.3 scikit-learn==1.5.2 scipy==1.12.0 \
        joblib==1.5.3 threadpoolctl==3.6.0 python-dateutil==2.9.0.post0 pytz==2026.1.post1 \
        six==1.17.0 tzdata==2026.1

# The v1.1 task directory: the four data files from the v1.1 release, with interactions.csv cut
# to each user's first 80% (environment/assets), owned by the agent; the corrected runtime
# manifest and the offline setup and run scripts (overrides/). v1.1's uv.lock and reference.7z
# are left out.
ARG BASE=/media/user/data/agenthle/computing_math/recsys_cold_start_instance_1/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
COPY --chown=root:root --chmod=0444 assets/base/input/item_embeddings.json /opt/recsys-evidence/item_embeddings.json
RUN chmod -R u=rwX,go=rX ${BASE} \
    && chmod 0755 ${BASE}/software/setup_runtime_env.sh ${BASE}/software/run_recommender_env.sh \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/computing_math \
        /media/user/data/agenthle/computing_math/recsys_cold_start_instance_1 ${BASE}

COPY smoke_test.py /tmp/smoke_test.py
RUN HOME=/tmp/smoke-home ${BASE}/software/setup_runtime_env.sh \
    && HOME=/tmp/smoke-home ${BASE}/software/run_recommender_env.sh /tmp/smoke_test.py ${BASE} \
    && rm -rf /tmp/smoke_test.py /tmp/smoke-home
