FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
RUN sed -i -e 's|http://archive.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20260501T000000Z/|g' \
           -e 's|http://security.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20260501T000000Z/|g' /etc/apt/sources.list \
    && apt-get update -o Acquire::Check-Valid-Until=false \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --allow-downgrades --no-install-recommends musescore3=3.2.3+dfsg2-11 \
         libpoppler118=22.02.0-2ubuntu0.12 libpoppler-glib8=22.02.0-2ubuntu0.12 \
    && rm -rf /var/lib/apt/lists/* \
    && /opt/python/bin/python -m pip install --no-cache-dir \
         mido==1.3.3 pretty-midi==0.2.11.post0 numpy==2.5.4 scipy==1.18.1 Pillow==12.3.0 PyMuPDF==1.28.2
RUN --mount=type=bind,source=assets/MuseScore.AppImage,target=/tmp/MuseScore.AppImage.source,readonly \
    echo 'a31b2da2dbcc2191bcc98beb7be5c15f2f517bedb3444def96fe3088b74d3a1e  /tmp/MuseScore.AppImage.source' | sha256sum -c - \
    && cp /tmp/MuseScore.AppImage.source /tmp/MuseScore.AppImage \
    && chmod +x /tmp/MuseScore.AppImage && mkdir -p /opt/musescore4 \
    && cd /opt/musescore4 && /tmp/MuseScore.AppImage --appimage-extract > /dev/null \
    && rm /tmp/MuseScore.AppImage \
    && printf '#!/bin/sh\nexec /opt/musescore4/squashfs-root/AppRun "$@"\n' > /usr/local/bin/musescore4 \
    && chmod +x /usr/local/bin/musescore4
