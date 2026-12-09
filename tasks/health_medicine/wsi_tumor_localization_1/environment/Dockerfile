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

# The Task's stack in the same Python, which v1.1's runs installed over the network (openslide
# in 27 of 34 configurations): openslide-python 1.4.7 with the OpenSlide 4.0.1 library
# (openslide-bin), Pillow 12 and Shapely 2 (v1.1's runtime manifest: pillow>=10,<13 and
# shapely>=2,<3), scikit-image, tifffile, scikit-learn (v1.1's VM had all three) and OpenCV.
# Ubuntu's openslide-tools (OpenSlide 3.4.1, what v1.1's VM had at
# /usr/lib/x86_64-linux-gnu/libopenslide.so.0) gives the openslide-show-properties and
# openslide-write-png commands, and libtiff-tools tiffinfo; v1.1 runs called both.
# No PyTorch and no pretrained pathology weights.
RUN python -m pip install --no-cache-dir \
        openslide-python==1.4.7 openslide-bin==4.0.1.2 pillow==12.3.0 shapely==2.2.0 \
        scikit-image==0.26.0 imageio==2.38.2 lazy-loader==0.6 networkx==3.7 tifffile==2026.11.16 \
        opencv-python-headless==5.1.0.95 scikit-learn==1.9.1 joblib==1.6.0 threadpoolctl==3.8.0 \
        narwhals==2.29.0 cloudpickle==3.1.3 \
    && apt-get update \
    && apt-get install -y --no-install-recommends openslide-tools libtiff-tools \
    && rm -rf /var/lib/apt/lists/*

# The v1.1 task directory. input/ holds v1.1's slide, renamed slide.tif (its bytes unchanged),
# and v1.1's unchanged wsi_tools.py, read-only and owned by root, so importing the helper writes
# no __pycache__ there; output/ is empty and the agent's. v1.1's runtime_env/pyproject.toml
# (an "optional runtime dependency manifest") is left out: the packages are installed.
# Everything in the task directory gets one modification time (2026-10-27 00:00 UTC), so no file
# stands out by its date. The inputs are staged from a bind mount in the same RUN that sets the
# owners and the date: touching the 3.26 GB slide in a later step would copy it into a second layer.
ARG BASE=/media/user/data/agenthle/health_medicine/wsi_tumor_localization_1/center_point
RUN --mount=type=bind,source=assets/center_point/input,target=/tmp/stage \
    install -d -o root -g root -m 0755 ${BASE}/input \
    && install -o root -g root -m 0644 /tmp/stage/tumor_001.tif ${BASE}/input/slide.tif \
    && install -o root -g root -m 0644 /tmp/stage/wsi_tools.py ${BASE}/input/wsi_tools.py \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/health_medicine \
        /media/user/data/agenthle/health_medicine/wsi_tumor_localization_1 ${BASE} \
    && find ${BASE} -exec touch -h -d @1793059200 {} +

COPY smoke_test.py /tmp/smoke_test.py
RUN su user -s /bin/bash -c "cd /tmp && HOME=/tmp/smoke-home PYTHONDONTWRITEBYTECODE=1 \
        OMP_NUM_THREADS=4 python /tmp/smoke_test.py ${BASE}" \
    && rm -rf /tmp/smoke_test.py /tmp/smoke-home
