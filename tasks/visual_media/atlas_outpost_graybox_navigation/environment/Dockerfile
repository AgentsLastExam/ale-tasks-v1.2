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

# Pillow 12.2.0, the version v1.1's VM had and v1.1 runs used to inspect review renders.
RUN python -m pip install --no-cache-dir pillow==12.2.0

# Blender 5.0.1 and Godot Engine 4.6.2, the official Linux builds, checked against the publishers'
# checksums: one Blender, the version every v1.1 run used (v1.1's image kept only 5.0.x).
# libopengl0 is the one library a bundled Blender library (MaterialX's GLSL renderer) needs that
# the base lacks. Both open from the application menu too.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libopengl0 \
    && rm -rf /var/lib/apt/lists/* \
    && curl -fsSL -o /tmp/blender.tar.xz \
        https://download.blender.org/release/Blender5.0/blender-5.0.1-linux-x64.tar.xz \
    && echo "8019580ee1b7262e505f4196a00237ccf743c88d205b38d34201510676e60b09  /tmp/blender.tar.xz" \
        | sha256sum -c - \
    && tar -xJf /tmp/blender.tar.xz -C /opt \
    && mv /opt/blender-5.0.1-linux-x64 /opt/blender-5.0.1 \
    && rm /tmp/blender.tar.xz \
    && ln -s /opt/blender-5.0.1/blender /usr/local/bin/blender \
    && install -m 0644 /opt/blender-5.0.1/blender.desktop /usr/share/applications/blender.desktop \
    && install -D -m 0644 /opt/blender-5.0.1/blender.svg \
        /usr/share/icons/hicolor/scalable/apps/blender.svg \
    && curl -fsSL -o /tmp/godot.zip \
        https://github.com/godotengine/godot/releases/download/4.6.2-stable/Godot_v4.6.2-stable_linux.x86_64.zip \
    && echo "b6e4d5a716085e9649905be2afe77f723f97853544fb33392ce3d32594c730a95d9eb4d1042ed51508904c9e1d996bd36b7c7a2bf4f93f5b1885e98d81b792e7  /tmp/godot.zip" \
        | sha512sum -c - \
    && install -d /opt/godot-4.6.2 \
    && unzip -q /tmp/godot.zip -d /opt/godot-4.6.2 \
    && rm /tmp/godot.zip \
    && ln -s /opt/godot-4.6.2/Godot_v4.6.2-stable_linux.x86_64 /usr/local/bin/godot \
    && printf '%s\n' '[Desktop Entry]' 'Type=Application' 'Name=Godot Engine 4.6.2' \
        'Comment=Godot game engine editor' 'Exec=godot %f' 'Icon=applications-games' \
        'Terminal=false' 'Categories=Development;IDE;' > /usr/share/applications/godot.desktop \
    && chown -R root:root /opt/blender-5.0.1 /opt/godot-4.6.2

# Blender's first start shows its Quick Setup splash until preferences exist; they are saved as
# its Continue button saves them, with the splash screen turned off in them (Preferences >
# Interface > Splash Screen), the application's own "don't show again".
RUN su user -s /bin/sh -c "blender -b --factory-startup --python-expr \
        'import bpy; bpy.context.preferences.view.show_splash = False; bpy.ops.wm.save_userpref()'" \
    && test -f /home/user/.config/blender/5.0/config/userpref.blend

# The task directory, owned by the agent: v1.1's starter under input/, with the overrides (the
# Godot project root moved from input/godot/ to input/, so the scene can load
# res://exports/atlas_outpost_blockout.gltf; the conventions written into TASK_PROMPT.md and
# layout_targets.json); fix_starter.py lays the starter's upright tile slabs flat, saves the .blend
# in Blender 5.0.1 and re-exports the starter glTF from it. v1.1's software/ launchers (Windows
# .bat files) are replaced by `blender` and `godot` on PATH; its reference archive is not staged.
ARG BASE=/media/user/data/agenthle/visual_media/atlas_outpost_graybox_navigation/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
COPY fix_starter.py /opt/ale-build/fix_starter.py
RUN rm ${BASE}/input/godot/project.godot \
    && su user -s /bin/sh -c "HOME=/tmp/fix-home blender -b --factory-startup \
        ${BASE}/input/blender/atlas_outpost_blockout.blend \
        --python /opt/ale-build/fix_starter.py -- ${BASE}/input" \
    && rm -rf /opt/ale-build /tmp/fix-home \
    && install -d -o user -g user ${BASE}/output \
    && chmod -R u+rwX,go+rX,go-w ${BASE} \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/visual_media \
        /media/user/data/agenthle/visual_media/atlas_outpost_graybox_navigation

# Smoke test, as the agent and offline: both programs start; Blender opens the starter, finds
# its 51 objects and exports glTF; Godot imports a copy of the starter project headless and its
# validation scene instances the starter glTF with the ten anchors.
COPY smoke_test.sh /opt/ale-build/smoke_test.sh
RUN su user -s /bin/bash -c "bash /opt/ale-build/smoke_test.sh ${BASE}/input" \
    && rm -rf /opt/ale-build
