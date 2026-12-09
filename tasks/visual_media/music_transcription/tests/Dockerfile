FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# MuseScore 3.2.3, the solver's, renders the independent copy of a submitted MusicXML score.
# xvfb gives MuseScore Studio 4 the X display it needs even for exports.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        musescore3=3.2.3+dfsg2-11 musescore3-common=3.2.3+dfsg2-11 \
        musescore-general-soundfont-small=0.2.1-1 xvfb xauth \
    && rm -rf /var/lib/apt/lists/*

# MuseScore Studio 4.7.5, v1.1's exporter of native scores, from its official AppImage,
# unpacked so it runs without FUSE.
ARG MUSESCORE4_URL=https://github.com/musescore/MuseScore/releases/download/v4.7.5/MuseScore-Studio-4.7.5.260831071-x86_64.AppImage
ARG MUSESCORE4_SHA256=a31b2da2dbcc2191bcc98beb7be5c15f2f517bedb3444def96fe3088b74d3a1e
RUN curl -fsSL --retry 5 -o /tmp/musescore4.AppImage "$MUSESCORE4_URL" \
    && echo "$MUSESCORE4_SHA256  /tmp/musescore4.AppImage" | sha256sum -c - \
    && chmod 0755 /tmp/musescore4.AppImage \
    && cd /opt && /tmp/musescore4.AppImage --appimage-extract > /dev/null \
    && mv /opt/squashfs-root /opt/musescore4 \
    && rm /tmp/musescore4.AppImage \
    && chown -R root:root /opt/musescore4 \
    && chmod -R u+rwX,go+rX,go-w /opt/musescore4

# The scorer: v1.1's notation, MIDI, PDF and image readers.
RUN python3 -m pip install --no-cache-dir \
        numpy==2.5.4 scipy==1.18.1 mido==1.3.3 pretty_midi==0.2.11.post0 pymupdf==1.28.2 \
        pillow==13.0.0
