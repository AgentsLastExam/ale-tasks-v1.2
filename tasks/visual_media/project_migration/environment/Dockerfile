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

# The audio, MIDI, image and XML libraries the public helpers in software/ and v1.1 runs used
# (v1.1 kept them in a separate /opt/ale-ardour/venv reached only through a wrapper shell).
RUN python -m pip install --no-cache-dir \
        soundfile==0.14.0 mido==1.3.3 pillow==13.0.0 lxml==6.1.3

# Ardour 6.9 as v1.1 had it (Ubuntu 22.04's packages, with luasession, ardour6-export and
# ardour6-lua) and its ACE plugins, among them ACE Fluid Synth and ACE Reasonable Synth; the
# soundfonts v1.1's VM had at the same paths: FluidR3_GM.sf2 (/usr/share/sounds/sf2) and
# MuseScore_General_Lite.sf3 (/usr/share/sounds/sf3). Xvfb for the headless helpers, ffmpeg,
# ImageMagick's import for the screenshot, binutils, pkg-config and the C/C++ compilers that
# software/build_batch_helper.py uses, and strace and gdb, which v1.1's VM had and v1.1 runs used
# to debug the export helpers.
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        ardour=1:6.9.0+ds0-1build1 ardour-data=1:6.9.0+ds0-1build1 \
        ardour-lv2-plugins=1:6.9.0+ds0-1build1 libfluidsynth3=2.2.5-1 \
        fluid-soundfont-gm=3.1-5.3 musescore-general-soundfont-small=0.2.1-1 \
        xvfb xauth ffmpeg imagemagick binutils pkg-config gcc g++ strace gdb \
    && rm -rf /var/lib/apt/lists/* \
    && echo "74594e8f4250680adf590507a306655a299935343583256f3b722c48a1bc1cb0  /usr/share/sounds/sf2/FluidR3_GM.sf2" | sha256sum -c - \
    && echo "916aaca6b0eb9f9083eb42399614acb2ff4ec72ce28dffff1814592a9696b479  /usr/share/sounds/sf3/MuseScore_General_Lite.sf3" | sha256sum -c -

# The third soundfont v1.1's VM had: MuseScore 4.7's "MS Basic.sf3", at the path of that VM's
# MuseScore 4 installation, taken from the official MuseScore Studio 4.7.5 AppImage.
ARG MUSESCORE4_URL=https://github.com/musescore/MuseScore/releases/download/v4.7.5/MuseScore-Studio-4.7.5.260831071-x86_64.AppImage
ARG MUSESCORE4_SHA256=a31b2da2dbcc2191bcc98beb7be5c15f2f517bedb3444def96fe3088b74d3a1e
RUN cd /tmp && curl -fsSL --retry 5 -o musescore4.AppImage "$MUSESCORE4_URL" \
    && echo "$MUSESCORE4_SHA256  musescore4.AppImage" | sha256sum -c - \
    && chmod 0755 musescore4.AppImage \
    && ./musescore4.AppImage --appimage-extract 'share/mscore4portable-4.7/sound/MS Basic.sf3' > /dev/null \
    && install -D -m 0644 "squashfs-root/share/mscore4portable-4.7/sound/MS Basic.sf3" \
        "/opt/musescore4/squashfs-root/share/mscore4portable-4.7/sound/MS Basic.sf3" \
    && rm -rf /tmp/musescore4.AppImage /tmp/squashfs-root \
    && echo "5ea2375e8bd7d8e71def1036978c1621e85b66934169b6a2744b27b9b3c2d99c  /opt/musescore4/squashfs-root/share/mscore4portable-4.7/sound/MS Basic.sf3" | sha256sum -c -

# v1.1's native helpers, built from source and checked byte for byte against v1.1's files
# (native/build_native.sh): the "Private Fluid Synth Dynamic" LV2 instrument, the export-start
# shim, which now waits 60 s instead of 6 s (as long as the verifier waits), and the batch export
# helper, in /opt/ale-ardour as on v1.1's VM.
COPY native/ /tmp/native/
RUN bash /tmp/native/build_native.sh && rm -rf /tmp/native

# The settings v1.1 supplied only inside its wrapper shell (/usr/local/bin/ale-migration-env)
# hold for every process: LV2 search path, Ardour's paths and the batch helper. The export-start
# shim is preloaded only into the Ardour programs, through the wrappers in /usr/local/bin.
ENV LV2_PATH=/opt/ale-ardour/lv2:/usr/local/lib/lv2:/usr/lib/lv2 \
    ARDOUR_CONFIG_PATH=/etc/ardour6:/usr/share/ardour6 \
    ARDOUR_DLL_PATH=/usr/lib/ardour6 \
    ARDOUR_DATA_PATH=/usr/share/ardour6 \
    ARDOUR_BATCH_HELPER=/opt/ale-ardour/lib/batch_export.so
RUN printf '%s\n' \
        'export LV2_PATH=/opt/ale-ardour/lv2:/usr/local/lib/lv2:/usr/lib/lv2' \
        'export ARDOUR_CONFIG_PATH=/etc/ardour6:/usr/share/ardour6' \
        'export ARDOUR_DLL_PATH=/usr/lib/ardour6' \
        'export ARDOUR_DATA_PATH=/usr/share/ardour6' \
        'export ARDOUR_BATCH_HELPER=/opt/ale-ardour/lib/batch_export.so' \
        > /etc/profile.d/ardour-migration.sh \
    && for program in ardour:/usr/bin/ardour ardour6-export:/usr/bin/ardour6-export \
            ardour6-lua:/usr/bin/ardour6-lua luasession:/usr/lib/ardour6/luasession; do \
        name=${program%%:*}; target=${program#*:}; \
        printf '#!/bin/sh\nexport LD_LIBRARY_PATH="/usr/lib/ardour6${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"\nexport LD_PRELOAD="/opt/ale-ardour/lib/export_ready.so${LD_PRELOAD:+:$LD_PRELOAD}"\nexec %s "$@"\n' \
            "$target" > /usr/local/bin/$name; \
        chmod 0755 /usr/local/bin/$name; \
    done

# Ardour's first-run welcome wizard, as its own "Apply" with the defaults leaves it (.a6, config,
# ui_config), so the GUI does not stop at it every start. The container has no sound hardware and
# PulseAudio has no device Ardour can open, so the config also shows Ardour's None (Dummy) audio
# system (hide-dummy-backend 0); the agent still chooses it in the Audio/MIDI Setup dialog.
COPY --chown=user:user ardour6/ /home/user/.config/ardour6/
RUN touch /home/user/.config/ardour6/.a6 \
    && chown -R user:user /home/user/.config/ardour6

# The task directory: v1.1's input project and public software (overrides/ holds the helper
# that now calls the wrapped Ardour programs and the interface notes without the wrapper
# shell), an empty output directory, owned by the agent. rebind.py points the project's MIDI
# search path at its interchange directory, as v1.1's setup did.
ARG BASE=/media/user/data/agenthle/visual_media/project_migration/celeste_symphonic_suite
COPY --chown=user:user assets/celeste_symphonic_suite/ ${BASE}/
COPY --chown=user:user overrides/ ${BASE}/
RUN python ${BASE}/software/rebind.py ${BASE}/input/project/project.ardour \
    && install -d -o user -g user ${BASE}/output \
    && chown -R user:user ${BASE} \
    && chmod -R u+rwX,go+rX,go-w ${BASE} \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/visual_media \
        /media/user/data/agenthle/visual_media/project_migration

# Smoke test, as the agent and offline: the Python libraries import, and headless Ardour opens the
# input project with the Private Fluid Synth Dynamic, ACE Fluid Synth and ACE Reverb available.
USER user
RUN python -c "import numpy, scipy, soundfile, mido, PIL, lxml" \
    && cp -r ${BASE}/input/project /tmp/smoke && python ${BASE}/software/rebind.py /tmp/smoke/project.ardour \
    && printf '%s\n' 'assert(load_session(arg[1], "project"))' 'local found = {}' \
        'for p in ARDOUR.LuaAPI.list_plugins():iter() do found[p.unique_id] = true end' \
        'for _, uri in ipairs({"urn:private:r08:fluid-dynamic", "urn:ardour:a-fluidsynth", "urn:ardour:a-reverb"}) do assert(found[uri], uri) end' \
        'Session:close()' 'print("SMOKE_OK")' > /tmp/smoke.lua \
    && luasession /tmp/smoke.lua /tmp/smoke > /tmp/smoke.log 2>&1 && grep -q SMOKE_OK /tmp/smoke.log \
    && rm -rf /tmp/smoke /tmp/smoke.lua /tmp/smoke.log /home/user/.config/ardour6/plugin_metadata \
        /home/user/.config/ardour6/sfdb /home/user/.cache/ardour6
USER root
