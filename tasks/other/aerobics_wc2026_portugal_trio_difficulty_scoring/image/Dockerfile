FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
COPY --from=uv /uv /usr/local/bin/uv
RUN sed -i -e 's|http://archive.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20260501T000000Z/|g' \
           -e 's|http://security.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20260501T000000Z/|g' /etc/apt/sources.list \
    && apt-get update -o Acquire::Check-Valid-Until=false \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --allow-downgrades --no-install-recommends \
        ffmpeg=7:4.4.2-0ubuntu0.22.04.1 vlc=3.0.16-1build7 \
        libreoffice-calc=1:7.3.7-0ubuntu0.22.04.10 \
        poppler-utils=22.02.0-2ubuntu0.12 libpoppler118=22.02.0-2ubuntu0.12 \
        libpoppler-glib8=22.02.0-2ubuntu0.12 xdg-utils \
    && rm -rf /var/lib/apt/lists/* \
    && uv python install 3.14.3 \
    && uv venv --python 3.14.3 /opt/cua-server/.venv \
    && chown -R user:user /home/user/.local /home/user/.cache/uv /opt/cua-server/.venv
ENV PATH="/opt/cua-server/.venv/bin:/home/user/.local/bin:${PATH}"
COPY --chown=user:user assets/input/ /home/user/aerobics_wc2026_portugal_trio_difficulty_scoring/variant_1/input/
COPY --chown=user:user assets/software/ /home/user/aerobics_wc2026_portugal_trio_difficulty_scoring/variant_1/software/
RUN mkdir -p /home/user/aerobics_wc2026_portugal_trio_difficulty_scoring/variant_1/output \
    /media/user/data/agenthle/other/aerobics_wc2026_portugal_trio_difficulty_scoring \
    && ln -s /home/user/aerobics_wc2026_portugal_trio_difficulty_scoring/variant_1 /media/user/data/agenthle/other/aerobics_wc2026_portugal_trio_difficulty_scoring/variant_1 \
    && chown -R user:user /home/user/aerobics_wc2026_portugal_trio_difficulty_scoring
