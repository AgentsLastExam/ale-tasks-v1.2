FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# The verifier's own copy of the solver's Ardour runtime (environment/Dockerfile): Ardour 6.9
# with the ACE plugins, the same three soundfonts at the same paths, and v1.1's native helpers
# built from source byte for byte. ffmpeg decodes audio for the scorer's PCM equivalence proof.
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
        ardour=1:6.9.0+ds0-1build1 ardour-data=1:6.9.0+ds0-1build1 \
        ardour-lv2-plugins=1:6.9.0+ds0-1build1 libfluidsynth3=2.2.5-1 \
        fluid-soundfont-gm=3.1-5.3 musescore-general-soundfont-small=0.2.1-1 \
        ffmpeg gcc g++ \
    && rm -rf /var/lib/apt/lists/* \
    && chown -R root:root /usr/local \
    && echo "74594e8f4250680adf590507a306655a299935343583256f3b722c48a1bc1cb0  /usr/share/sounds/sf2/FluidR3_GM.sf2" | sha256sum -c - \
    && echo "916aaca6b0eb9f9083eb42399614acb2ff4ec72ce28dffff1814592a9696b479  /usr/share/sounds/sf3/MuseScore_General_Lite.sf3" | sha256sum -c -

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

# The same native files as the solver's image, among them the export-start shim that waits 60 s, so
# plugins that load their samples in the background (a soundfont in SF3 format) are ready before
# the render starts.
COPY native/ /tmp/native/
RUN bash /tmp/native/build_native.sh && rm -rf /tmp/native

# The Ardour programs as the solver has them, the export-start shim preloaded; and the account that
# reopens and renders delivered projects, which has no home and reads nothing of the scorer.
RUN for program in ardour6-export:/usr/bin/ardour6-export luasession:/usr/lib/ardour6/luasession; do \
        name=${program%%:*}; target=${program#*:}; \
        printf '#!/bin/sh\nexport LD_LIBRARY_PATH="/usr/lib/ardour6${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"\nexport LD_PRELOAD="/opt/ale-ardour/lib/export_ready.so${LD_PRELOAD:+:$LD_PRELOAD}"\nexec %s "$@"\n' \
            "$target" > /usr/local/bin/$name; \
        chmod 0755 /usr/local/bin/$name; \
    done \
    && useradd --system --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin ardour-render

# The scorer: v1.1's audio, MIDI and project readers, and Pillow to read the screenshot.
RUN python3 -m pip install --no-cache-dir \
        numpy==2.5.4 scipy==1.18.1 soundfile==0.14.0 mido==1.3.3 pillow==13.0.0

# Smoke test: headless Ardour, run as the render account with the environment native.py gives
# it, opens an empty session and sees the installed plugins; their list (type, unique id, name) is
# kept as /opt/ale-ardour/installed_plugins.tsv for the inventory check (migration/inventory.py).
RUN mkdir -p /tmp/smoke-home && chown ardour-render /tmp/smoke-home \
    && printf '%s\n' 'assert(load_session(arg[1], "smoke"))' 'local found = {}' \
        'local out = assert(io.open(arg[2], "w"))' \
        'for p in ARDOUR.LuaAPI.list_plugins():iter() do found[p.unique_id] = true; out:write(string.format("%d\t%s\t%s\n", p.type, p.unique_id, p.name)) end' \
        'out:close()' \
        'for _, uri in ipairs({"urn:private:r08:fluid-dynamic", "urn:ardour:a-fluidsynth", "urn:ardour:a-reverb"}) do assert(found[uri], uri) end' \
        'Session:close()' 'print("SMOKE_OK")' > /tmp/smoke.lua \
    && su -s /bin/sh ardour-render -c 'export HOME=/tmp/smoke-home LV2_PATH=/opt/ale-ardour/lv2:/usr/local/lib/lv2:/usr/lib/lv2 ARDOUR_CONFIG_PATH=/etc/ardour6:/usr/share/ardour6 ARDOUR_DLL_PATH=/usr/lib/ardour6 ARDOUR_DATA_PATH=/usr/share/ardour6; ardour6-new_empty_session /tmp/smoke-home/smoke smoke && luasession /tmp/smoke.lua /tmp/smoke-home/smoke /tmp/smoke-home/plugins.tsv' > /tmp/smoke.log 2>&1 \
    && grep -q SMOKE_OK /tmp/smoke.log \
    && sort -u /tmp/smoke-home/plugins.tsv > /opt/ale-ardour/installed_plugins.tsv \
    && grep -qP '^2\turn:ardour:a-reverb\tACE Reverb$' /opt/ale-ardour/installed_plugins.tsv \
    && rm -rf /tmp/smoke-home /tmp/smoke.lua /tmp/smoke.log
