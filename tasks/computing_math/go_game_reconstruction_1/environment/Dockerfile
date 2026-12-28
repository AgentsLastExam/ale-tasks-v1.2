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

# Sabaki 0.52.2's runtime libraries (v1.1's env/packages-linux sabaki-runtime-libs). A
# container has no FUSE, so the AppImage extracts itself and runs, with the same command.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libfuse2 libnss3 libnspr4 libatk1.0-0 libatk-bridge2.0-0 libcups2 libdrm2 libgbm1 \
        libgtk-3-0 libasound2 libxcomposite1 libxdamage1 libxfixes3 libxrandr2 libxkbcommon0 \
        libpango-1.0-0 libcairo2 libatspi2.0-0 libxshmfence1 libx11-xcb1 libxss1 libxtst6 \
        libsecret-1-0 libnotify4 \
    && rm -rf /var/lib/apt/lists/*
ENV APPIMAGE_EXTRACT_AND_RUN=1
RUN echo 'APPIMAGE_EXTRACT_AND_RUN=1' >> /etc/environment \
    && echo 'export APPIMAGE_EXTRACT_AND_RUN=1' > /etc/profile.d/appimage.sh

# sgfmill, the task card's SGF library, for reading and checking SGF files.
RUN python -m pip install --no-cache-dir sgfmill==1.1.1

# The v1.1 task directory: input/ and software/ from the v1.1 data release, owned by the agent.
ARG BASE=/media/user/data/agenthle/computing_math/go_game_reconstruction_1/base
COPY --chown=user:user assets/base/ ${BASE}/
RUN install -d -o user -g user ${BASE}/output \
    && chmod 0755 ${BASE}/software/sabaki-v0.52.2-linux-x64.AppImage \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/computing_math \
        /media/user/data/agenthle/computing_math/go_game_reconstruction_1

COPY instrument.py entry.js recorder.py /opt/
COPY entry.conf /etc/supervisor/conf.d/05-sabaki.conf
RUN cd /opt && app=${BASE}/software/sabaki-v0.52.2-linux-x64.AppImage \
    && "$app" --appimage-extract >/dev/null && mv squashfs-root sabaki \
    && python3 -I instrument.py && chmod -R a+rX sabaki \
    && rm "$app" && ln -s /opt/sabaki/sabaki "$app"
