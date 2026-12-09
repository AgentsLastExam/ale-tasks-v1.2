FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# ---- common tools: identical in every v1.1 Linux Task, so Docker builds them once ----
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        file unzip zip p7zip-full xz-utils bzip2 jq bc ripgrep tree sqlite3 poppler-utils \
        xdotool wmctrl xxd time \
    && rm -rf /var/lib/apt/lists/* \
    && ln -s /opt/python/bin/python3 /usr/local/bin/python \
    && ln -s /opt/python/bin/pip3 /usr/local/bin/pip \
    && chown -R root:root /usr/local
# ---- end of the common tools ----

# ---- standard Python packages: identical wherever a Task brings no runtime of its own ----
RUN python -m pip install --no-cache-dir \
        numpy==2.5.4 scipy==1.18.1 pandas==3.1.1 matplotlib==3.11.2 openpyxl==3.1.5 pyyaml==6.0.3
# ---- end of the standard Python packages ----

ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4

# The v1.1 task directory: input/ from the v1.1 data release (environment/assets) with this
# rebuild's two edited inputs (overrides/): cluster_state.txt ends with the revision 16 rollout
# history, and task_prompt.md lists it and no longer gives example cause labels. Directories
# 0755, files 0644, owned by the agent; output/ is empty. The inputs and their directories then
# get one timestamp (2026-10-27 00:00 UTC, the source snapshot): COPY keeps each source file's,
# which marked the edited cluster_state.txt, whose rollout history decides safe_to_rollback. v1.1's
# software/README.txt ("no special software is required") and its encrypted reference archive
# are not staged.
ARG BASE=/media/user/data/agenthle/computing_math/k8s_payment_api_root_cause_analysis/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN chmod -R u=rwX,go=rX ${BASE} \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/computing_math \
        /media/user/data/agenthle/computing_math/k8s_payment_api_root_cause_analysis ${BASE} \
    && find ${BASE} -exec touch -h -d @1793059200 {} +

COPY --chmod=0755 smoke.sh /tmp/smoke.sh
RUN su user -s /bin/bash -c "/tmp/smoke.sh ${BASE}" && rm /tmp/smoke.sh \
    && test -z "$(find /home/user ! -user user)"
