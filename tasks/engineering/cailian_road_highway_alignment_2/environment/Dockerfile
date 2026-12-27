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

# ---- standard Python packages: identical wherever a Task brings no runtime of its own ----
RUN python -m pip install --no-cache-dir \
        numpy==2.5.4 scipy==1.18.1 pandas==3.1.1 matplotlib==3.11.2 openpyxl==3.1.5 pyyaml==6.0.3
# ---- end of the standard Python packages ----

# ---- FreeCAD 1.1.3 with the Road workbench (tests/Dockerfile has the same lines) ----
# The official AppImage, Road at commit 1ee9e10, and road-python: Road's pyproj for the
# AppImage's Python 3.11. All root-owned. A container has no FUSE, so the AppImage extracts
# itself and runs, with the same command.
ARG FREECAD_URL=https://github.com/FreeCAD/FreeCAD/releases/download/1.1.3/FreeCAD_1.1.3-Linux-x86_64-py311.AppImage
ARG FREECAD_SHA256=3a853eb69ee595f779f2255dbf80a765926981d8ff68903cefee4dfb03a8f5ef
ARG ROAD_COMMIT=1ee9e1081d6bfc93d64a765154ea845697f2d312
COPY road-python-requirements.txt /tmp/road-python-requirements.txt
RUN install -d -m 0755 /opt/cailian-road \
    && curl -fsSLo /opt/cailian-road/FreeCAD.AppImage "$FREECAD_URL" \
    && echo "$FREECAD_SHA256  /opt/cailian-road/FreeCAD.AppImage" | sha256sum -c - \
    && chmod 0755 /opt/cailian-road/FreeCAD.AppImage \
    && git init -q /opt/cailian-road/Road \
    && git -C /opt/cailian-road/Road fetch -q --depth 1 https://github.com/HakanSeven12/Road "$ROAD_COMMIT" \
    && git -C /opt/cailian-road/Road checkout -q FETCH_HEAD \
    && test "$(git -C /opt/cailian-road/Road rev-parse HEAD)" = "$ROAD_COMMIT" \
    && rm -rf /opt/cailian-road/Road/.git \
    && python -m pip install --no-cache-dir --no-compile --no-deps --only-binary=:all: \
        --python-version 3.11 --implementation cp --abi cp311 \
        --platform manylinux_2_28_x86_64 --ignore-requires-python \
        --target /opt/cailian-road/road-python --require-hashes \
        -r /tmp/road-python-requirements.txt \
    && rm /tmp/road-python-requirements.txt \
    && chmod -R u=rwX,go=rX /opt/cailian-road
ENV APPIMAGE_EXTRACT_AND_RUN=1
RUN echo 'APPIMAGE_EXTRACT_AND_RUN=1' >> /etc/environment \
    && echo 'export APPIMAGE_EXTRACT_AND_RUN=1' > /etc/profile.d/appimage.sh
# ---- end of FreeCAD ----

# The agent's own Python gets pyproj too, for coordinate work outside FreeCAD (v1.1's card
# lists it among the task's system packages).
RUN python -m pip install --no-cache-dir pyproj==3.7.2

# The v1.1 task directory: input/ and software/ from the v1.1 data release, owned by the
# agent, finished as the task's own start() did: software/prepare_runtime.py links
# software/runtime to /opt/cailian-road and writes software/open_road.sh. The release's
# scoring adapter (native_adapter.py, entry.FCMacro) and the instruction template are not
# staged; overrides/ holds the corrected Road compatibility patch.
ARG BASE=/media/user/data/agenthle/engineering/cailian_road_highway_alignment_2/base
COPY --chown=user:user assets/base/ ${BASE}/
COPY --chown=user:user overrides/ ${BASE}/
RUN install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/engineering \
        /media/user/data/agenthle/engineering/cailian_road_highway_alignment_2 \
    && cd ${BASE} && runuser -u user -- python3 software/prepare_runtime.py software \
    && rm software/prepare_runtime.py \
    && test "$(readlink software/runtime)" = /opt/cailian-road \
    && test -x software/open_road.sh
