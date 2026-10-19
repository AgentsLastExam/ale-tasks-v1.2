FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
RUN sed -i -e 's|http://archive.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20260501T000000Z/|g' \
           -e 's|http://security.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20260501T000000Z/|g' /etc/apt/sources.list \
    && apt-get update -o Acquire::Check-Valid-Until=false \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --allow-downgrades --no-install-recommends \
         musescore3=3.2.3+dfsg2-11 ffmpeg poppler-utils=22.02.0-2ubuntu0.12 \
         libpoppler118=22.02.0-2ubuntu0.12 libpoppler-glib8=22.02.0-2ubuntu0.12 \
    && rm -rf /var/lib/apt/lists/*
COPY --chown=user:user assets/input/ /home/user/music_transcription/dorico_prelude/input/
RUN mkdir -p /home/user/music_transcription/dorico_prelude/output \
    && chown -R user:user /home/user/music_transcription
