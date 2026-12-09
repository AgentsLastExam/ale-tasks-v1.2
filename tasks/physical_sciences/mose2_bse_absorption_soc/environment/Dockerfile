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

# NumPy, SciPy, Matplotlib and Pillow (with Matplotlib) above are what v1.1's runs used to plot
# and post-process; v1.1's software/bin/python was a Python 3.11 without any of them.

# Quantum ESPRESSO 6.7MaX (conda-forge qe 6.7.0: pw.x, bands.x, pp.x, projwfc.x, plotband.x),
# Open MPI 4.1.6, OpenBLAS 0.3.32, ScaLAPACK 2.2.0, FFTW 3.3.10, GCC/gfortran 14.3 and the
# BerkeleyGW 4.0 complex build (no HDF5) with its source tree and documentation: v1.1's release
# archive, unchanged (assets/runtime, sha256 checked), plus kgrid.x built from that tree.
# BerkeleyGW's examples are not in the tree (examples/ holds only their download script).
ARG BASE=/media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user --chmod=0755 assets/base/software/libexec/pw2bgw-spinor.x ${BASE}/software/libexec/pw2bgw-spinor.x
COPY --chown=user:user overrides/ ${BASE}/
COPY install_qe_bgw.sh /tmp/install_qe_bgw.sh
RUN --mount=type=bind,source=assets/runtime/qe-bgw-6.7.0-4.0-linux-x86_64.tar.zst,target=/tmp/qe-bgw.tar.zst \
    apt-get update \
    && apt-get install -y --no-install-recommends zstd make \
    && rm -rf /var/lib/apt/lists/* \
    && bash /tmp/install_qe_bgw.sh /tmp/qe-bgw.tar.zst ${BASE} \
    && rm /tmp/install_qe_bgw.sh \
    && chown -R root:root /opt/qe-bgw-6.7.0-4.0 \
    && install -d -o user -g user ${BASE}/output \
    && chown -R user:user ${BASE}/software \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/physical_sciences \
        /media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc ${BASE}

# Smoke test as the agent user with a scratch HOME: versions, kgrid.x, and a two-rank SOC
# pw.x run on the staged structure and pseudopotentials through the software/bin wrappers.
COPY smoke_test.sh /tmp/smoke_test.sh
RUN su user -s /bin/bash -c "HOME=/tmp/smoke-home OMP_NUM_THREADS=1 bash /tmp/smoke_test.sh ${BASE}" \
    && rm -rf /tmp/smoke_test.sh /tmp/smoke-home
