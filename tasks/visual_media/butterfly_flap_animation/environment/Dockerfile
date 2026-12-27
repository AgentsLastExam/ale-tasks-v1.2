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

RUN python -m pip install --no-cache-dir \
        numpy==2.5.4 scipy==1.18.1 pandas==3.1.1 matplotlib==3.11.2 openpyxl==3.1.5 pyyaml==6.0.3

# What v1.1's routes used: OpenCV (15 runs installed it), Pillow, imageio with imageio-ffmpeg
# (29 runs fetched it for an H.264 encoder: v1.1's VM had no ffmpeg on PATH), PyAV (one run
# encoded with it), and ffmpeg/ffprobe with libx264 from Ubuntu. The libraries Blender links
# against that the base lacks.
RUN python -m pip install --no-cache-dir \
        opencv-python-headless==5.0.0.93 pillow==12.2.0 imageio==2.38.1 imageio-ffmpeg==0.6.0 av==17.0.1 \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
        ffmpeg libxi6 libxxf86vm1 libxfixes3 libxrender1 libxkbcommon0 libxkbcommon-x11-0 \
        libsm6 libice6 libgl1 libegl1 libglu1-mesa libgl1-mesa-dri \
    && rm -rf /var/lib/apt/lists/*

# Blender 5.0.1, the version v1.1's VM had (one run rendered its full-score video with it),
# from blender.org's release tarball; sha256 from blender-5.0.1.sha256 of that release.
ARG BLENDER_SHA256=8019580ee1b7262e505f4196a00237ccf743c88d205b38d34201510676e60b09
RUN curl -fsSL -o /tmp/blender.tar.xz \
        https://download.blender.org/release/Blender5.0/blender-5.0.1-linux-x64.tar.xz \
    && echo "${BLENDER_SHA256}  /tmp/blender.tar.xz" | sha256sum -c - \
    && tar -xJf /tmp/blender.tar.xz -C /opt \
    && mv /opt/blender-5.0.1-linux-x64 /opt/blender \
    && rm /tmp/blender.tar.xz \
    && ln -s /opt/blender/blender /usr/local/bin/blender \
    && chown -R root:root /usr/local

# The v1.1 task directory, owned by the agent: the artwork and the spec (the repository's
# any-software spec, worded as the instruction is); no After Effects launcher, no reference.
ARG BASE=/media/user/data/agenthle/visual_media/butterfly_flap_animation/base
COPY --chown=user:user assets/butterfly.jpeg ${BASE}/input/butterfly.jpeg
COPY --chown=user:user task_spec.md ${BASE}/input/task_spec.md
RUN install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/visual_media \
        /media/user/data/agenthle/visual_media/butterfly_flap_animation ${BASE} ${BASE}/input \
    && chmod 0644 ${BASE}/input/butterfly.jpeg ${BASE}/input/task_spec.md

# Smoke test, as the agent with a scratch HOME: the Python packages import and OpenCV keeps to 8
# threads, ffmpeg encodes H.264 that ffprobe reads, imageio-ffmpeg and PyAV encode, and Blender
# renders 30 frames headless with Cycles on the CPU into an H.264 MP4 through its own FFmpeg
# (EEVEE and Workbench also render headless here, through Mesa's EGL).
COPY --chmod=0644 smoke_test.py /tmp/smoke_test.py
USER user
RUN export HOME=/tmp/smoke-home OMP_NUM_THREADS=8 OPENCV_FOR_THREADS_NUM=8 && mkdir -p $HOME && cd $HOME \
    && python /tmp/smoke_test.py \
    && blender -b --factory-startup --python-exit-code 1 --python /tmp/smoke_test.py -- --blender \
    && ffprobe -v error -select_streams v:0 -show_entries stream=codec_name -of csv=p=0 $HOME/blender.mp4 | grep -qx h264 \
    && cd / && rm -rf /tmp/smoke-home
# Blender's first-run Quick Setup dialog: the user preferences saved, as its Continue button does.
RUN HOME=/home/user blender -b --python-expr "import bpy; bpy.ops.wm.save_userpref()" > /dev/null \
    && test -f /home/user/.config/blender/5.0/config/userpref.blend
USER root
RUN rm /tmp/smoke_test.py
