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

# The task's software, laid out as in the v1.1 image (owners and modes included): the
# official FreeCAD 1.1.3 AppImage in /opt/ale-freecad, linked from /opt/cailian-road beside
# the Road workbench at commit 1ee9e10 and road-python, a --target install of Road's pyproj
# for FreeCAD's Python 3.11. Xvfb and the apt NumPy, SciPy and pyproj are the task card's
# requiredSystemPackages (NumPy and SciPy are in the userland above).
RUN apt-get update \
    && apt-get install -y --no-install-recommends xvfb python3-pyproj \
    && rm -rf /var/lib/apt/lists/*
ARG FREECAD_URL=https://github.com/FreeCAD/FreeCAD/releases/download/1.1.3/FreeCAD_1.1.3-Linux-x86_64-py311.AppImage
ARG FREECAD_SHA256=3a853eb69ee595f779f2255dbf80a765926981d8ff68903cefee4dfb03a8f5ef
RUN install -d -m 0755 /opt/ale-freecad /opt/cailian-road \
    && curl -fsSLo /opt/ale-freecad/FreeCAD.AppImage "$FREECAD_URL" \
    && echo "$FREECAD_SHA256  /opt/ale-freecad/FreeCAD.AppImage" | sha256sum -c - \
    && chown 1000:1000 /opt/ale-freecad/FreeCAD.AppImage \
    && chmod 0755 /opt/ale-freecad/FreeCAD.AppImage \
    && ln -s ../ale-freecad/FreeCAD.AppImage /opt/cailian-road/FreeCAD.AppImage
ARG ROAD_COMMIT=1ee9e1081d6bfc93d64a765154ea845697f2d312
COPY road-python-requirements.txt /tmp/road-python-requirements.txt
RUN git init -q /opt/cailian-road/Road \
    && git -C /opt/cailian-road/Road fetch -q --depth 1 https://github.com/HakanSeven12/Road "$ROAD_COMMIT" \
    && git -C /opt/cailian-road/Road checkout -q FETCH_HEAD \
    && test "$(git -C /opt/cailian-road/Road rev-parse HEAD)" = "$ROAD_COMMIT" \
    && rm -rf /opt/cailian-road/Road/.git \
    && /usr/bin/python3 -m pip install --no-cache-dir --no-compile --no-deps --only-binary=:all: \
        --python-version 3.11 --implementation cp --abi cp311 \
        --platform manylinux_2_28_x86_64 --ignore-requires-python \
        --target /opt/cailian-road/road-python --require-hashes \
        -r /tmp/road-python-requirements.txt \
    && rm /tmp/road-python-requirements.txt \
    && find /opt/cailian-road/Road -type f -exec chmod 0644 {} + \
    && find /opt/cailian-road/Road /opt/cailian-road/road-python -type f -exec chown 1000:1000 {} + \
    && find /opt/cailian-road/Road /opt/cailian-road/road-python -type d -exec chmod 0755 {} +

# A container has no FUSE, so AppImages extract themselves and run; in the v1.1 VM the
# AppImage mounted itself instead. Either way it starts with the same command.
ENV APPIMAGE_EXTRACT_AND_RUN=1
RUN echo 'APPIMAGE_EXTRACT_AND_RUN=1' >> /etc/environment \
    && echo 'export APPIMAGE_EXTRACT_AND_RUN=1' > /etc/profile.d/appimage.sh

# The v1.1 task directory: input/ and software/ from the v1.1 data release, without the
# encrypted reference archive, with the owner and mode the v1.1 image gave each entry
# (v11-modes.txt).
ARG BASE=/media/user/data/agenthle/engineering/cailian_road_highway_alignment_2/base
COPY assets/base/ ${BASE}/
COPY v11-modes.txt /tmp/v11-modes.txt
RUN chown 1000:1000 /media/user/data/agenthle \
    && while read -r mode owner path; do \
        chown "$owner" "/media/user/data/agenthle/$path" \
        && chmod "$mode" "/media/user/data/agenthle/$path" || exit 1; \
    done < /tmp/v11-modes.txt \
    && test "$(find /media/user/data/agenthle -mindepth 1 | wc -l)" = "$(wc -l < /tmp/v11-modes.txt)" \
    && rm /tmp/v11-modes.txt

# Before the agent started, this task's own start() (setup_native.py), not v1.1's generic
# staging, finished the directory as user: it made output/, packed the same input and
# software files into base/.native-setup.tar.gz and extracted them over the old ones
# (0644 then), and ran software/prepare_runtime.py, which linked software/runtime to
# /opt/cailian-road and wrote software/open_road.sh. The recorded agent's first listing
# shows exactly this.
RUN cd ${BASE} \
    && runuser -u user -- sh -c 'umask 022 \
        && mkdir output \
        && chmod 0644 input/* software/* \
        && tar -czf .native-setup.tar.gz input/* software/* \
        && python3 software/prepare_runtime.py software' \
    && test "$(readlink software/runtime)" = /opt/cailian-road \
    && test -x software/open_road.sh
