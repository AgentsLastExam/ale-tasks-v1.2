FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# ---- common tools: identical in every v1.1 Linux Task, so Docker builds them once ----
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        file unzip zip p7zip-full xz-utils bzip2 jq bc ripgrep tree sqlite3 poppler-utils \
        xdotool wmctrl xxd time \
    && rm -rf /var/lib/apt/lists/* \
    && ln -s /opt/python/bin/python3 /usr/local/bin/python \
    && ln -s /opt/python/bin/pip3 /usr/local/bin/pip \
    && chown -R root:root /usr/local
# ---- end of the common tools ----

# ImageMagick's identify, which two v1.1 configurations used to inspect the TIFF frames.
RUN apt-get update \
    && apt-get install -y --no-install-recommends imagemagick \
    && rm -rf /var/lib/apt/lists/*

# The Task's runtime in the system Python, offline: v1.1's input/runtime_env lock (NumPy 2.2.6,
# Pillow 11.0.0, tifffile 2024.8.30) with imagecodecs, without which tifffile cannot read the LZW
# frames; SciPy 1.15.3 and scikit-image 0.25.2, the versions v1.1's VM had (28 and 27 of its 30
# configurations with logs imported them); Matplotlib and OpenCV for looking at frames; CPU-only
# PyTorch 2.11.0, which v1.1's VM had, and Cellpose 3.1.1.3, which 8 of v1.1's 15 full scores used.
# Cellpose 3.1.1.x declares numpy<2.1, so it is installed without dependencies next to the lock's
# NumPy 2.2.6 (its cyto3 masks on these frames are identical under NumPy 2.0.2 and 2.2.6), with its
# runtime dependencies pinned. six 1.17.0 and python-xlib 0.33 came with the base image's
# /opt/python up to 0.1.1 (the accepted runs had them); 0.1.3 no longer ships them, so they are
# pinned here.
RUN python -m pip install --no-cache-dir \
        --index-url https://download.pytorch.org/whl/cpu --extra-index-url https://pypi.org/simple \
        torch==2.11.0+cpu jinja2==3.1.6 markupsafe==3.0.4 filelock==4.3.0 fsspec==2026.9.0 \
        mpmath==1.3.0 networkx==3.7 setuptools==81.0.0 sympy==1.14.0 typing-extensions==4.16.0 \
    && python -m pip install --no-cache-dir \
        numpy==2.2.6 pillow==11.0.0 tifffile==2024.8.30 imagecodecs==2026.11.11 \
        scipy==1.15.3 scikit-image==0.25.2 imageio==2.38.2 lazy-loader==0.6 packaging==26.3 \
        matplotlib==3.11.2 contourpy==1.4.0 cycler==0.12.1 fonttools==4.68.0 kiwisolver==1.5.1 \
        pyparsing==3.3.3 python-dateutil==4.0.0 tzdata==2026.6 \
        opencv-python-headless==5.1.0.95 fastremap==1.21.0 fill-voids==2.1.2 natsort==8.4.0 \
        numba==0.68.1 llvmlite==0.50.0 roifile==2026.11.6 tqdm==4.70.1 \
        six==1.17.0 python-xlib==0.33 \
    && python -m pip install --no-cache-dir --no-deps cellpose==3.1.1.3

# The packages' command-line tools (cellpose, tifffile, f2py, torchrun, ...) live in
# /opt/python/bin, which is not on the agent's PATH; link each one /usr/local/bin does not have.
RUN for f in /opt/python/bin/*; do n=$(basename "$f"); [ -e "/usr/local/bin/$n" ] || ln -s "$f" "/usr/local/bin/$n"; done

# Cellpose's cyto3, cyto2 and nuclei weights with their size models in Cellpose's default model
# directory, owned by the agent, so Cellpose never downloads (v1.1 runs downloaded them).
COPY --chown=user:user assets/cellpose-models/ /home/user/.cellpose/models/
RUN printf '%s\n' \
        "2dc3087a8abd7da46d1ab0ddd5824639933cc3ff63b382af3fa1939a392db93c  cyto3" \
        "87f91feb48019b4dfb0400e7bbb89aca5873368686815aa7b4431c0faee97fc5  size_cyto3.npy" \
        "0c2ff54f8cf38aeccceb119b72ae82285bbda2efb15cc493dde43de917d95d81  cyto2torch_0" \
        "c69a3688d61a93eb8da1592ff6f501d89a441b33668b1992170bd119557e0974  size_cyto2torch_0.npy" \
        "89ca45e4a45048d5010d29621466b1274b91b3dcb9714dce9f9e90a9a8671303  nucleitorch_0" \
        "a79107c9f284b569dd65f3a7363014d613a3403241c062822f07b6f026b4d3ef  size_nucleitorch_0.npy" \
        | (cd /home/user/.cellpose/models && sha256sum -c --quiet -) \
    && chown user:user /home/user/.cellpose && chmod 0755 /home/user/.cellpose /home/user/.cellpose/models \
    && chmod 0644 /home/user/.cellpose/models/*

# Numerical libraries, PyTorch, Numba and imagecodecs use the 4 CPUs the Task declares, not the
# Host's cores that os.cpu_count() reports (PyTorch would start 64 threads on a 128-core Host).
ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 NUMBA_NUM_THREADS=4 \
    TIFFFILE_NUM_THREADS=4

# The v1.1 task directory with v1.1's 30 frames of sequence 01 and the 30 frames of sequence 02
# (byte-identical to the Cell Tracking Challenge's Fluo-C2DL-Huh7/01 and /02), an empty output/,
# no ground truth, no reference archive and no runtime_env/ or software/ (v1.1's uv bootstrap,
# which needs the network). Owned by the agent; directories 0755, files 0644.
ARG BASE=/media/user/data/agenthle/life_sciences/cell_tracking_instance_1/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
RUN [ "$(cd ${BASE}/input && find 01 -type f | LC_ALL=C sort | xargs cat | sha256sum | cut -d' ' -f1)" = 7cdff709cb1ad6aaf7c5eba409dc1662be84cebe08237d7af87b9e4758b1032b ] \
    && [ "$(cd ${BASE}/input && find 02 -type f | LC_ALL=C sort | xargs cat | sha256sum | cut -d' ' -f1)" = 40647ac5b98b4c1dd61fe2a893b3ee4e1d48eedd487615ba67d6b2185ca9e4c8 ] \
    && [ "$(find ${BASE}/input -type f | wc -l)" = 60 ] \
    && test -z "$(find /media/user/data -iname '*reference*' -o -iname '*_GT' -o -iname 'man_*')" \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/life_sciences \
        /media/user/data/agenthle/life_sciences/cell_tracking_instance_1 ${BASE} \
    && chmod 0755 /media/user /media/user/data /media/user/data/agenthle \
        /media/user/data/agenthle/life_sciences /media/user/data/agenthle/life_sciences/cell_tracking_instance_1 ${BASE} \
    && find ${BASE}/input -type d -exec chmod 0755 {} + && find ${BASE}/input -type f -exec chmod 0644 {} +

# Build check, as the agent with a scratch HOME and no network: versions and threads, tifffile and
# Pillow read a frame, scikit-image segments it, Cellpose cyto3, cyto2 and nuclei load offline and
# cyto3 segments a frame, OpenCV and Matplotlib work. It leaves nothing behind.
COPY smoke_test.py /tmp/smoke/smoke_test.py
RUN smoke=$(mktemp -d) && chown user:user "$smoke" && chmod -R a+rX /tmp/smoke \
    && runuser -u user -- env HOME="$smoke" MPLCONFIGDIR="$smoke/mpl" \
        CELLPOSE_LOCAL_MODELS_PATH=/home/user/.cellpose/models python /tmp/smoke/smoke_test.py ${BASE} \
    && rm -rf "$smoke" /tmp/smoke \
    && test -z "$(find ${BASE}/output -mindepth 1)" \
    && test -z "$(find /home/user ! -user user)" \
    && python -m pip check | grep -v -x "cellpose 3.1.1.3 has requirement numpy<2.1,>=1.20.0, but you have numpy 2.2.6." | { ! grep .; }
