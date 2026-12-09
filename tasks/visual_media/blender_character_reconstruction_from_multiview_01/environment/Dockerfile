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

# The image libraries v1.1 runs used to read the five views and compare their own renders with
# them (Pillow, scikit-image, OpenCV), several of which v1.1's VM lacked and runs installed from
# the network. No image-to-3D reconstruction model: building the mesh is the Task.
RUN python -m pip install --no-cache-dir \
        pillow==13.0.0 scikit-image==0.26.0 opencv-python-headless==4.13.0.92 \
        imageio==2.37.3 lazy-loader==0.5 networkx==3.6.1 tifffile==2026.4.11

# Blender 5.0.1, the version the instruction names, from blender.org's official Linux build, as
# `blender` on PATH and in the desktop's application menu. It brings its own Python 3.11 with
# NumPy, as on v1.1's VM. It draws and renders (EEVEE, Workbench, Cycles) on the CPU through
# the base's Mesa (llvmpipe).
ARG BLENDER_URL=https://download.blender.org/release/Blender5.0/blender-5.0.1-linux-x64.tar.xz
ARG BLENDER_SHA256=8019580ee1b7262e505f4196a00237ccf743c88d205b38d34201510676e60b09
RUN curl -fsSL --retry 5 -o /tmp/blender.tar.xz "$BLENDER_URL" \
    && echo "$BLENDER_SHA256  /tmp/blender.tar.xz" | sha256sum -c - \
    && tar -xJf /tmp/blender.tar.xz -C /opt \
    && rm /tmp/blender.tar.xz \
    && mv /opt/blender-5.0.1-linux-x64 /opt/blender-5.0.1 \
    && chown -R root:root /opt/blender-5.0.1 \
    && chmod -R u+rwX,go+rX,go-w /opt/blender-5.0.1 \
    && ln -s /opt/blender-5.0.1/blender /usr/local/bin/blender \
    && sed -e 's|^Exec=blender|Exec=/opt/blender-5.0.1/blender|' \
        -e 's|^Icon=blender|Icon=/opt/blender-5.0.1/blender.svg|' \
        /opt/blender-5.0.1/blender.desktop > /usr/share/applications/blender.desktop

# Mesa's software renderer starts one thread per host CPU, not per CPU the sandbox may use; on a
# large host that made one 2048 x 2048 EEVEE render five times slower (345 s against 65 s at 8
# threads). 8 is the sandbox's [environment].cpus.
ENV LP_NUM_THREADS=8

# Blender's first-start Quick Setup, as its own Continue button leaves it: the agent's
# preferences saved once, so Blender opens straight to the scene.
USER user
RUN blender -b --factory-startup --python-expr \
        "import bpy; bpy.ops.wm.save_userpref()" > /tmp/userpref.log 2>&1 \
    && test -f /home/user/.config/blender/5.0/config/userpref.blend \
    && rm /tmp/userpref.log
USER root

# The task directory: v1.1's brief, guides and five views, the camera guide with the render
# engine Blender 5.0.1 accepts (overrides/), and an empty output directory, owned by the agent.
ARG BASE=/media/user/data/agenthle/visual_media/blender_character_reconstruction_from_multiview_01/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN install -d -o user -g user ${BASE}/output ${BASE}/output/submission \
    && chmod -R u+rwX,go+rX,go-w ${BASE} \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/visual_media \
        /media/user/data/agenthle/visual_media/blender_character_reconstruction_from_multiview_01

# Smoke test, as the agent with a scratch home: the image packages import, and Blender 5.0.1
# exports and imports OBJ and GLB and renders with EEVEE and Workbench without a display.
COPY --chmod=0644 smoke_test.py /tmp/smoke_test.py
USER user
RUN export HOME=$(mktemp -d) \
    && python -c "import numpy, scipy, pandas, matplotlib.pyplot, PIL.Image, skimage.measure, skimage.metrics, cv2" \
    && python -m pip check \
    && blender --version | grep -qx 'Blender 5.0.1' \
    && if blender -b --factory-startup --python-exit-code 1 --python /tmp/smoke_test.py \
            > "$HOME/smoke.log" 2>&1 && grep -q '^SMOKE_OK$' "$HOME/smoke.log"; \
        then rm -rf "$HOME"; else cat "$HOME/smoke.log"; exit 1; fi
USER root
RUN rm /tmp/smoke_test.py
