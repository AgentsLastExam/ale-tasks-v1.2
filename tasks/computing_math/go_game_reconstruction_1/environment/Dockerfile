FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.1

# ---- v1.1 Linux userland: identical in every v1.1 Linux Task, so the layers are shared ----
# The v1.1 image was one desktop for every task. Each Task keeps its own software plus this
# general layer of it, as the v1.1 agent found it:
# - the general tools agents reached for regardless of task;
# - /usr/bin/python3, Ubuntu's 3.10, with the per-user packages v1.1 gave it, and uv's
#   CPython 3.11.15 and 3.14.3 as python3.11 and python3.14 in ~/.local/bin;
# - first on PATH, the CUA server's Python 3.14.3 environment. v1.1's agent inherited the
#   PATH of the desktop service that started it, so its `python` and `python3` were that
#   environment's interpreter, with that environment's packages and no pip.
# ALE's own 3.12 stays reachable as python3.12, the name shared verification looks for.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ripgrep jq poppler-utils file p7zip-full bc imagemagick ghostscript ffmpeg graphviz \
        xdotool wmctrl rsync netcat-openbsd iputils-ping bind9-dnsutils net-tools \
        cmake gfortran pkg-config \
        python-is-python3 python3-pip python3-venv python3.10-venv python3.10-dev ipython3 \
        python3-pil python3-pil.imagetk python3-tk python3-lxml python3-requests python3-yaml \
        python3-bs4 python3-html5lib python3-jsonschema python3-dateutil python3-tz \
        python3-six python3-simplejson python3-reportlab python3-plotly python3-rich \
        python3-pygments python3-pexpect python3-paramiko python3-psycopg2 python3-xlib \
        python3-flask python3-numpy python3-scipy python3-matplotlib python3-sympy \
        python3-networkx python3-setuptools python3-wheel \
    && rm -rf /var/lib/apt/lists/* \
    && ln -sf /opt/python/bin/python3.12 /usr/local/bin/python3.12 \
    && ln -sf /usr/bin/python3 /usr/local/bin/python3 \
    && ln -sf /usr/bin/pip3 /usr/local/bin/pip3
COPY --from=ghcr.io/astral-sh/uv:0.11.3 /uv /uvx /usr/local/bin/
COPY v11-userland-requirements.txt v11-cua-venv-requirements.txt /tmp/v11/
RUN runuser -u user -- env HOME=/home/user python3 -m pip install --user --no-cache-dir \
        --no-warn-script-location -r /tmp/v11/v11-userland-requirements.txt
RUN runuser -u user -- env HOME=/home/user uv python install --no-cache 3.11.15 3.14.3 \
    && install -d -o user -g user /opt/cua-server \
    && runuser -u user -- env HOME=/home/user \
        uv venv --no-cache --python 3.14.3 --prompt cua-server /opt/cua-server/.venv \
    && runuser -u user -- env HOME=/home/user uv pip install --no-cache --no-deps \
        --python /opt/cua-server/.venv/bin/python -r /tmp/v11/v11-cua-venv-requirements.txt \
    && rm -rf /tmp/v11
ENV PATH=/opt/cua-server/.venv/bin:/home/user/.local/bin:/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
# ---- end of the v1.1 Linux userland ----

# Sabaki's runtime: v1.1's sabaki-runtime-libs package (env/packages-linux).
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libfuse2 libnss3 libnspr4 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 libgbm1 \
        libgtk-3-0 libasound2 libxcomposite1 libxdamage1 libxfixes3 libxrandr2 libxkbcommon0 \
        libpango-1.0-0 libcairo2 libatspi2.0-0 libxshmfence1 libx11-xcb1 libxss1 libxtst6 \
        libsecret-1-0 libnotify4 \
    && rm -rf /var/lib/apt/lists/*

# A container has no FUSE, so AppImages extract themselves and run; in the v1.1 VM the
# AppImage mounted itself instead. Either way it starts with the same command.
ENV APPIMAGE_EXTRACT_AND_RUN=1
RUN echo 'APPIMAGE_EXTRACT_AND_RUN=1' >> /etc/environment \
    && echo 'export APPIMAGE_EXTRACT_AND_RUN=1' > /etc/profile.d/appimage.sh

# The v1.1 task directory: input/ and software/ from the v1.1 data release, without the
# encrypted reference archive, with the owner and mode the v1.1 image gave each entry
# (v11-modes.txt). Before the agent started, v1.1's runner then made output/ and marked
# every file under software/ executable (ale_run task_data/baked_in_sandbox.py).
ARG BASE=/media/user/data/agenthle/computing_math/go_game_reconstruction_1/base
COPY assets/base/ ${BASE}/
COPY v11-modes.txt /tmp/v11-modes.txt
RUN chown 1000:1000 /media/user/data/agenthle \
    && while read -r mode owner path; do \
        chown "$owner" "/media/user/data/agenthle/$path" \
        && chmod "$mode" "/media/user/data/agenthle/$path" || exit 1; \
    done < /tmp/v11-modes.txt \
    && test "$(find /media/user/data/agenthle -mindepth 1 | wc -l)" = "$(wc -l < /tmp/v11-modes.txt)" \
    && rm /tmp/v11-modes.txt \
    && install -d -o 1000 -g 1000 -m 0755 ${BASE}/output \
    && find ${BASE}/software -type f -exec chmod +x {} +
