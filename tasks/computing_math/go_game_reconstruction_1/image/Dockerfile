FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
RUN set -eu; \
    curl -fLsS --retry 3 --connect-timeout 20 https://github.com/astral-sh/uv/releases/download/0.11.3/uv-x86_64-unknown-linux-gnu.tar.gz -o /tmp/uv-release.tar.gz; \
    echo "c0f3236f146e55472663cfbcc9be3042a9f1092275bbe3fe2a56a6cbfd3da5ce  /tmp/uv-release.tar.gz" | sha256sum -c -; \
    tar -xzOf /tmp/uv-release.tar.gz uv-x86_64-unknown-linux-gnu/uv > /usr/local/bin/uv; \
    echo "fa5fc652fa5ed5b44fa8e7dda507f27975c02f59643787fd8ab4bf36f1ba7438  /usr/local/bin/uv" | sha256sum -c -; \
    chmod 0755 /usr/local/bin/uv; \
    rm /tmp/uv-release.tar.gz

# Sabaki's AppImage requires these libraries, as in the original task setup.
RUN apt-get update && apt-get install -y --no-install-recommends \
    libfuse2 libnss3 libnspr4 libatk1.0-0 libatk-bridge2.0-0 libcups2 \
    libdrm2 libgbm1 libgtk-3-0 libasound2 libxcomposite1 libxdamage1 \
    libxfixes3 libxrandr2 libxkbcommon0 libpango-1.0-0 libcairo2 \
    libatspi2.0-0 libxshmfence1 libx11-xcb1 libxss1 libxtst6 \
    libsecret-1-0 libnotify4 xdotool \
    && rm -rf /var/lib/apt/lists/*

COPY --chown=user:user assets/input/ /home/user/go_game_reconstruction_1/base/input/
COPY --chown=user:user assets/software/ /home/user/go_game_reconstruction_1/base/software/

# The container provider has no /dev/fuse. AppImage's own extract-and-run mode
# keeps the staged binary and command intact while avoiding a FUSE mount.
ENV APPIMAGE_EXTRACT_AND_RUN=1 \
    VNC_RESOLUTION=1920x1080 \
    PATH="/opt/cua-server/.venv/bin:/home/user/.local/bin:${PATH}"
RUN chmod 0755 /home/user/go_game_reconstruction_1/base/software/sabaki-v0.52.2-linux-x64.AppImage \
    && chmod 0755 /usr/local/bin/uv \
    && mkdir -p /home/user/go_game_reconstruction_1/base/output \
    && chown -R user:user /home/user/go_game_reconstruction_1/base \
    && uv python install 3.14.3 \
    && uv venv --python 3.14.3 /opt/cua-server/.venv \
    && uv pip install --python /opt/cua-server/.venv/bin/python numpy==2.4.4 pandas==3.0.2 Pillow==12.2.0 python-xlib==0.33 \
    && chown -R user:user /opt/cua-server/.venv /home/user/.cache/uv /home/user/.local

# The shared verifier uses the same pinned SGF parser as the former verifier image.
RUN python3 -m pip install --no-cache-dir sgfmill==1.1.1
