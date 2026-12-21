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

# Reading the dashboard without image input: Tesseract OCR with its English data (v1.1's VM had
# /usr/bin/tesseract; four v1.1 runs read the three dashboard-only findings with it) and
# ImageMagick (identify and convert, which v1.1's VM had and two of its configurations used).
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        tesseract-ocr=4.1.1-2.1build1 tesseract-ocr-eng=1:4.00~git30-7274cfa-1.1 \
        imagemagick=8:6.9.11.60+dfsg-1.3ubuntu0.22.04.5 \
    && rm -rf /var/lib/apt/lists/*

# The task's runtime in the system Python: input/runtime_env/uv.lock's pandas 2.3.3 with the
# lock's numpy for Python >= 3.11 (2.4.4) and its python-dateutil, pytz, six and tzdata, plus
# Pillow 12.2.0, which v1.1's VM had and 12 of its configurations used to crop and zoom the
# dashboard. v1.1's wrapper pointed at a .runtime/ overlay that was never installed.
RUN python -m pip install --no-cache-dir \
        pandas==2.3.3 numpy==2.4.4 python-dateutil==2.9.0.post0 pytz==2026.1.post1 six==1.17.0 \
        tzdata==2026.1 pillow==12.2.0

# The v1.1 task directory, owned by the agent (directories 0755, files 0644): input/ from the
# v1.1 data release with this rebuild's task_description.txt, software/ with a wrapper that runs
# the system Python (overrides/), and an empty output/. Every entry gets one modification time,
# so no date tells which inputs this rebuild rewrote.
ARG BASE=/media/user/data/agenthle/computing_math/cost_optimization_1/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
COPY prepare_usage.py /tmp/prepare_usage.py
RUN python /tmp/prepare_usage.py ${BASE}/input/resource_usage.csv \
    && rm /tmp/prepare_usage.py \
    && chmod -R u=rwX,go=rX ${BASE} \
    && chmod 0755 ${BASE}/software/python_cost_optimization.sh \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/computing_math \
        /media/user/data/agenthle/computing_math/cost_optimization_1 ${BASE} \
    && find ${BASE} -exec touch -h -d @1775001600 {} +

# Build-time proof, as the agent with a scratch HOME: the wrapper's pandas reads the inputs,
# Pillow and ImageMagick crop the dashboard, and Tesseract reads the three dashboard-only findings.
# It leaves the task directory empty of outputs and with its one modification time.
COPY smoke_test.py /tmp/smoke_test.py
RUN su user -s /bin/bash -c "HOME=/tmp/smoke-home python /tmp/smoke_test.py ${BASE}" \
    && rm -rf /tmp/smoke_test.py /tmp/smoke-home \
    && test -z "$(find ${BASE}/output -mindepth 1)" \
    && test "$(find ${BASE} -printf '%T@\n' | sort -u)" = 1775001600.0000000000
