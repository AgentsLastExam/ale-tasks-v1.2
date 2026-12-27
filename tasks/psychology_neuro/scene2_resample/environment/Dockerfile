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

# nibabel reads and writes NIfTI. v1.1 runs downloaded it; without a network it has to be here.
RUN python -m pip install --no-cache-dir nibabel==5.5.0

# 3D Slicer 5.0.3, the official linux-amd64 package (revision 30893): the same tree as v1.1's
# Neurodesk image, without its Apptainer wrapper and bundled Miniconda. The libraries are the
# ones the base lacks by ldd over Slicer's bin/ and lib/: libGLU, the xcb-util set of Qt's xcb
# platform plugin, and libodbc/libpq for Qt's SQL drivers. Without /dev/dri, Mesa renders in
# software. Tesseract OCR, which v1.1's VM had and v1.1 runs used to read Slicer's settings off screenshots.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libglu1-mesa libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-render-util0 \
        libxcb-xinerama0 libodbc2 libpq5 \
        tesseract-ocr tesseract-ocr-eng \
    && rm -rf /var/lib/apt/lists/*
ARG SLICER_URL=https://download.slicer.org/bitstream/62cc52d2aa08d161a31c1af0
ARG SLICER_SHA256=418a931ebd95ce1b724288e87b10258d8c7e0a70b8f3fc437ac9b83562da46b5
RUN curl -fsSL --retry 5 -o /tmp/slicer.tar.gz "$SLICER_URL" \
    && echo "$SLICER_SHA256  /tmp/slicer.tar.gz" | sha256sum -c - \
    && tar -xzf /tmp/slicer.tar.gz -C /opt --no-same-owner \
    && rm /tmp/slicer.tar.gz \
    && chown -R root:root /opt/Slicer-5.0.3-linux-amd64 \
    && chmod -R u+rwX,go+rX,go-w /opt/Slicer-5.0.3-linux-amd64
# Slicer keeps its revision settings and extensions in <install>/NA-MIC; the link sends them to
# the agent's home so the install stays root-owned. Slicer.ini skips the startup disclaimer
# dialog, as its "Don't show this message again" box would (the stored value is the Ok button).
RUN install -d -o user -g user /home/user/.local /home/user/.local/share \
        /home/user/.local/share/NA-MIC /home/user/.config /home/user/.config/NA-MIC \
    && ln -s /home/user/.local/share/NA-MIC /opt/Slicer-5.0.3-linux-amd64/NA-MIC \
    && printf '[MainWindow]\nDontShowDisclaimerMessage=1024\n' > /home/user/.config/NA-MIC/Slicer.ini \
    && chown user:user /home/user/.config/NA-MIC/Slicer.ini

# The task directory: v1.1's three inputs (the statistical map, the ROI mask and the smoothed
# distractor mask) and a launcher that opens Slicer with them, owned by the agent, and the
# Desktop path the instruction names.
ARG BASE=/media/user/data/agenthle/psychology_neuro/scene2_resample/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/software/ ${BASE}/software/
RUN install -d -o user -g user ${BASE}/output /home/user/Desktop/psychology_neuro \
        /home/user/Desktop/psychology_neuro/scene2_resample \
    && ln -s ${BASE} /home/user/Desktop/psychology_neuro/scene2_resample/base \
    && chown -h user:user /home/user/Desktop/psychology_neuro/scene2_resample/base \
    && chmod 0755 ${BASE}/software/launch_gui.sh \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/psychology_neuro \
        /media/user/data/agenthle/psychology_neuro/scene2_resample
