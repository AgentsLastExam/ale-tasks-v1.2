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


# ffmpeg and ffprobe, which v1.1 runs looked for to inspect and decode the reference video.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/*

# Blender 5.0.1, the version v1.1's VM had, from the official Linux build (VSE, OBJ import and
# export and Rigify are built in), as `blender` and in the desktop's application menu. The base
# image has the X, GL and xz libraries it loads.
ARG BLENDER_URL=https://download.blender.org/release/Blender5.0/blender-5.0.1-linux-x64.tar.xz
ARG BLENDER_SHA256=8019580ee1b7262e505f4196a00237ccf743c88d205b38d34201510676e60b09
RUN curl -fsSL --retry 5 -o /tmp/blender.tar.xz "$BLENDER_URL" \
    && echo "$BLENDER_SHA256  /tmp/blender.tar.xz" | sha256sum -c - \
    && tar -xJf /tmp/blender.tar.xz -C /opt \
    && mv /opt/blender-5.0.1-linux-x64 /opt/blender-5.0.1 \
    && rm /tmp/blender.tar.xz \
    && chown -R root:root /opt/blender-5.0.1 \
    && chmod -R u+rwX,go+rX,go-w /opt/blender-5.0.1 \
    && ln -s /opt/blender-5.0.1/blender /usr/local/bin/blender \
    && sed 's|^Exec=.*|Exec=/opt/blender-5.0.1/blender %f|' /opt/blender-5.0.1/blender.desktop \
        > /usr/share/applications/blender.desktop \
    && install -D -m 0644 /opt/blender-5.0.1/blender.svg \
        /usr/share/icons/hicolor/scalable/apps/blender.svg

# The Python packages v1.1 runs used or installed to read the video and estimate the pose:
# OpenCV (headless), imageio with its ffmpeg plugin, Pillow, and MediaPipe 0.10.14, the version
# v1.1 runs installed, which has both the legacy solutions API (mp.solutions.pose) and the Tasks
# API; MediaPipe 0.10.30 and later have only the Tasks API, and 0.10.15-0.10.21 require
# numpy < 2. Its metadata also names opencv-contrib-python and JAX, which neither API imports:
# it goes in without dependencies beside the ones it uses. PyPI deleted MediaPipe's releases before
# 0.10.15 (2026-12), so its cp312 manylinux wheel is in assets/mediapipe-0.10.14, checked against
# SHA256SUMS: repacked from the install in an earlier image of this Task, every one of its 587 files
# matching the hash its original RECORD lists.
RUN --mount=type=bind,source=assets/mediapipe-0.10.14,target=/tmp/mediapipe-0.10.14 \
    (cd /tmp/mediapipe-0.10.14 && sha256sum --check --strict --quiet SHA256SUMS) \
    && python -m pip install --no-cache-dir \
        opencv-python-headless==5.1.0.95 imageio==2.38.2 imageio-ffmpeg==0.8.1 pillow==13.0.0 \
        absl-py==2.5.1 attrs==26.1.0 flatbuffers==25.12.19 protobuf==4.25.9 sounddevice==0.5.6 \
        cffi==2.1.1 pycparser==3.12 \
    && python -m pip install --no-cache-dir --no-deps /tmp/mediapipe-0.10.14/mediapipe-0.10.14-*.whl

# CPU-only PyTorch 2.11.0 with torchvision 0.26.0 (v1.1's VM had torch in its system Python and
# one run used torchvision's Keypoint R-CNN), with their dependencies.
RUN python -m pip install --no-cache-dir \
        --index-url https://download.pytorch.org/whl/cpu --extra-index-url https://pypi.org/simple \
        torch==2.11.0+cpu torchvision==0.26.0+cpu jinja2==3.1.6 markupsafe==3.0.4 \
        filelock==4.2.12 fsspec==2026.9.0 mpmath==1.3.0 networkx==3.7 setuptools==81.0.0 \
        sympy==1.14.0 typing-extensions==4.16.0

# Model files the agent cannot download offline: MediaPipe's pose landmarker (full and heavy,
# float16, version 1) in /opt/models/mediapipe; the legacy pose solution's lite and heavy models
# where it fetches them on first use (its full model is in the wheel); torchvision's COCO
# Keypoint R-CNN weights in the agent's torch hub cache, where torchvision looks for them.
ARG MP_MODELS=https://storage.googleapis.com/mediapipe-models/pose_landmarker
ARG RCNN=/home/user/.cache/torch/hub/checkpoints/keypointrcnn_resnet50_fpn_coco-fc266e95.pth
RUN install -d -m 0755 /opt/models /opt/models/mediapipe \
    && for m in full heavy; do \
        curl -fsSL --retry 5 -o /opt/models/mediapipe/pose_landmarker_$m.task \
            "$MP_MODELS/pose_landmarker_$m/float16/1/pose_landmarker_$m.task"; \
    done \
    && cd /opt/models/mediapipe \
    && printf '%s  %s\n' \
        5134a3aad27a58b93da0088d431f366da362b44e3ccfbe3462b3827a839011b1 pose_landmarker_full.task \
        64437af838a65d18e5ba7a0d39b465540069bc8aae8308de3e318aad31fcbc7b pose_landmarker_heavy.task \
        | sha256sum -c - \
    && chmod 0644 /opt/models/mediapipe/*.task \
    && cd /opt/python/lib/python3.12/site-packages/mediapipe/modules/pose_landmark \
    && for m in lite heavy; do \
        curl -fsSL --retry 5 -o pose_landmark_$m.tflite \
            "https://storage.googleapis.com/mediapipe-assets/pose_landmark_$m.tflite"; \
    done \
    && printf '%s  %s\n' \
        1150dc68a713b80660b90ef46ce4e85c1c781bb88b6e3512cc64e6a685ba5588 pose_landmark_lite.tflite \
        59e42d71bcd44cbdbabc419f0ff76686595fd265419566bd4009ef703ea8e1fe pose_landmark_heavy.tflite \
        | sha256sum -c - \
    && chmod 0644 pose_landmark_lite.tflite pose_landmark_heavy.tflite \
    && install -d -o user -g user /home/user/.cache/torch /home/user/.cache/torch/hub \
        /home/user/.cache/torch/hub/checkpoints \
    && curl -fsSL --retry 5 -o "$RCNN" \
        https://download.pytorch.org/models/keypointrcnn_resnet50_fpn_coco-fc266e95.pth \
    && echo "fc266e953d2b302cdcbb9ae66f71f6b0d4649928bf02dc573961e361e4918926  $RCNN" \
        | sha256sum -c - \
    && chown user:user "$RCNN"

# MPFB 2.0.18, the MakeHuman add-on for Blender that v1.1 runs downloaded, installed and enabled
# for the agent as a Blender extension. It brings MakeHuman's base mesh, rigs and their skin
# weights; its only poses are T-poses. Blender's splash screen is turned off in the same
# preferences.
ARG MPFB_URL=https://extensions.blender.org/download/sha256:c075b3e9b94b8e5556a5f03f4653602d02ea306de08126e8f55ed6dee28a2dad/add-on-mpfb-v2.0.18.zip
ARG MPFB_SHA256=c075b3e9b94b8e5556a5f03f4653602d02ea306de08126e8f55ed6dee28a2dad
RUN curl -fsSL --retry 5 -o /tmp/mpfb.zip "$MPFB_URL" \
    && echo "$MPFB_SHA256  /tmp/mpfb.zip" | sha256sum -c - \
    && chmod 0644 /tmp/mpfb.zip \
    && su user -s /bin/sh -c 'cd /home/user && blender --background --command extension \
        install-file --repo user_default --enable /tmp/mpfb.zip' \
    && su user -s /bin/sh -c "cd /home/user && blender --background --python-expr 'import bpy; \
bpy.context.preferences.view.show_splash = False; bpy.ops.wm.save_userpref()'" \
    && rm /tmp/mpfb.zip

# The v1.1 task directory, owned by the agent: input/ holds the character, its material file
# (overrides/: the five texture lines naming the author's own macOS files removed) and the
# reference video; character.obj names character.mtl instead of rig_task_unrigged.mtl, the file
# it was exported with. output/ starts empty. software/ (a Windows launcher and stale notes) is
# gone.
ARG BASE=/media/user/data/agenthle/visual_media/human_mesh_animation_reproduction/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
ARG OBJ_SHA256=fa60c9ff39d18d145f306608ce896c42cd257a2ad6f2dd738cc3ca6608bab05c
RUN sed -i '3s/^mtllib rig_task_unrigged\.mtl$/mtllib character.mtl/' ${BASE}/input/character.obj \
    && echo "$OBJ_SHA256  ${BASE}/input/character.obj" | sha256sum -c - \
    && install -d -o user -g user ${BASE}/output \
    && chown -R user:user ${BASE} \
    && chmod -R u+rwX,go+rX,go-w ${BASE} \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/visual_media \
        /media/user/data/agenthle/visual_media/human_mesh_animation_reproduction

# Smoke test, as the agent: Blender runs, MPFB builds a human with its default rig and weights,
# Rigify loads, Blender reads the video and the character; OpenCV, imageio and ffprobe read all
# 60 frames; MediaPipe's legacy pose solution at all three complexities, both pose landmarker
# models and Keypoint R-CNN find the figure in the first frame.
# Then nothing in the agent's home belongs to another account, and the image holds no pose
# library: no .bvh or .mhpose file, no MakeHuman pose pack, no pose JSON but MPFB's T-poses.
COPY --chmod=0644 smoke_test.py /tmp/smoke_test.py
USER user
RUN cd /home/user && python /tmp/smoke_test.py ${BASE}/input
USER root
RUN rm /tmp/smoke_test.py \
    && test -z "$(find /home/user ! -user user)" \
    && test -z "$(find / -xdev \( -iname '*.bvh' -o -iname '*.mhpose' -o -iname '*poses01*' \
        -o -iname '*system_poses*' \) -print -quit)" \
    && test -z "$(find / -xdev -path '*/poses/*' -name '*.json' ! -name 't-pose.json' -print -quit)"
