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

# libgfortran5, which matRad's prebuilt IPOPT mex (thirdParty/IPOPT/ipopt.mexoct640a64) links
# against from the system, as on v1.1's VM; without it matRad reports "IPOPT mex interface not
# available for OCTAVE!".
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgfortran5 \
    && /opt/python/bin/python3 -I -c 'import ctypes; ctypes.CDLL("libgfortran.so.5")' \
    && rm -rf /var/lib/apt/lists/*

# The task's pinned rtplan-matrad environment at /opt/rtplan-matrad, root-owned: conda-forge
# GNU Octave 6.4.0 (build h01f1e5b_1) and Python 3.10.8, every conda package pinned by URL and
# MD5 in the explicit lock (the v1.1 image's env, conda-meta), with the QA packages pip-installed
# at the versions v1.1's runs imported (pip list in the v1.1 image, dependencies included; tqdm,
# which v1.1 had and one run imported). micromamba 2.3.3 only installs the lock and is removed
# with its package cache; its HOME is scratch, so nothing lands in the agent's home.
COPY rtplan-matrad-linux-64.lock /tmp/rtplan-matrad.lock
RUN curl -fsSL -o /tmp/micromamba.tar.bz2 \
        https://github.com/mamba-org/micromamba-releases/releases/download/2.3.3-0/micromamba-linux-64.tar.bz2 \
    && echo "e7274528ceb9c20d048a428d6c22d7e02e268f8ffb762c4c365422347c8b8ba2  /tmp/micromamba.tar.bz2" | sha256sum -c - \
    && mkdir /tmp/mm && tar -xjf /tmp/micromamba.tar.bz2 -C /tmp/mm bin/micromamba \
    && HOME=/tmp/mm MAMBA_ROOT_PREFIX=/tmp/mm/root /tmp/mm/bin/micromamba create -y -q \
        -p /opt/rtplan-matrad --file /tmp/rtplan-matrad.lock \
    && rm -rf /tmp/mm /tmp/micromamba.tar.bz2 /tmp/rtplan-matrad.lock \
    && /opt/rtplan-matrad/bin/python -m pip install --no-cache-dir --no-warn-script-location \
        numpy==2.2.6 scipy==1.15.3 scikit-image==0.25.2 matplotlib==3.10.9 pillow==12.2.0 \
        pydicom==3.0.1 pymedphys==0.41.0 numba==0.65.0 h5py==3.16.0 tqdm==4.68.2 \
        contourpy==1.3.2 cycler==0.12.1 fonttools==4.62.1 kiwisolver==1.5.0 pyparsing==3.3.2 \
        python-dateutil==2.9.0.post0 six==1.17.0 llvmlite==0.47.0 networkx==3.4.2 imageio==2.37.3 \
        tifffile==2025.5.10 lazy-loader==0.5 tomlkit==0.14.0 typing-extensions==4.15.0 tzdata==2026.2 \
    && /opt/rtplan-matrad/bin/python -m pip freeze > /opt/rtplan-matrad/pip-freeze.txt \
    && chown -R root:root /opt/rtplan-matrad \
    && test -x /opt/rtplan-matrad/bin/octave-6.4.0

# matRad at commit c014dc82 (v1.1's /opt/matrad-c014dc82, the same tracked tree), root-owned.
# Its git history is not kept, only .git/HEAD, which matRad_version reads for the commit id, and
# matRad/phantoms/PROSTATE.mat is removed: it holds the uncorrupted structures this Task's input
# was made from (11 v1.1 runs opened it). On first use matRad hard-links each precompiled Octave
# 6.4 mex (*.mexoct640a64) to *.mex beside it, which a read-only checkout refuses ("IPOPT mex
# interface not available"), so the build makes those links.
RUN git clone -q --filter=blob:none --no-checkout https://github.com/e0404/matRad.git /opt/matrad-c014dc82 \
    && git -C /opt/matrad-c014dc82 checkout -q c014dc82d620bace0836eb8cc420fe33c19cdb87 \
    && rm -rf /opt/matrad-c014dc82/.git /opt/matrad-c014dc82/matRad/phantoms/PROSTATE.mat \
    && mkdir /opt/matrad-c014dc82/.git \
    && echo c014dc82d620bace0836eb8cc420fe33c19cdb87 > /opt/matrad-c014dc82/.git/HEAD \
    && cd /opt/matrad-c014dc82 \
    && for m in thirdParty/IPOPT/ipopt thirdParty/ompMC/omc_matrad \
                matRad/doseCalc/MCsquare/matRad_sparseBeamletsReaderMCsquare; do \
           ln "$m.mexoct640a64" "$m.mex"; done \
    && chown -R root:root /opt/matrad-c014dc82 && chmod -R a+rX,go-w /opt/matrad-c014dc82 \
    && test -f /opt/matrad-c014dc82/thirdParty/IPOPT/ipopt.mexoct640a64

# python, python3 and pip are the rtplan-matrad environment's (the instruction's "Python 3.10
# with pydicom / pymedphys / ..."); /opt/python stays for the base image's own tools. The
# environment ignores user site-packages. `octave` is the environment's Octave, set up as
# software/run_matrad.sh sets it up. Numerical libraries use the 4 CPUs the Task declares
# (in a container they size their pools by the host's cores).
COPY --chmod=0755 octave /usr/local/bin/octave
RUN ln -sf /opt/rtplan-matrad/bin/python3 /usr/local/bin/python3 \
    && ln -sf /opt/rtplan-matrad/bin/python3 /usr/local/bin/python \
    && ln -sf /opt/rtplan-matrad/bin/pip /usr/local/bin/pip \
    && ln -sf /opt/rtplan-matrad/bin/pip /usr/local/bin/pip3 \
    && chown -h root:root /usr/local/bin/python3 /usr/local/bin/python /usr/local/bin/pip /usr/local/bin/pip3
ENV PYTHONNOUSERSITE=1 OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 NUMBA_NUM_THREADS=4

# The v1.1 task directory: input/ from the v1.1 data release with this rebuild's text files
# (overrides/), software/run_matrad.sh calling the environment directly (overrides/), and an
# empty output/. fix_inputs.py replaces the invalid Implementation Class UID in the DICOM files
# and recomputes manifest.json. v1.1's reference.7z is left out. Owned by the agent,
# directories 0755, files 0644, the wrapper 0755. Every file and directory then gets one
# timestamp, the one v1.1's VM showed for the input files (2026-05-23 11:22 UTC): COPY keeps each
# source file's and fix_inputs.py writes at build time, which would mark the edited files.
ARG BASE=/media/user/data/agenthle/health_medicine/prostate_imrt_matrad_reproduction/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
COPY fix_inputs.py /tmp/fix_inputs.py
RUN /opt/rtplan-matrad/bin/python -I /tmp/fix_inputs.py ${BASE}/input && rm /tmp/fix_inputs.py \
    && chown -R user:user ${BASE} && chmod -R u=rwX,go=rX ${BASE} \
    && chmod 0755 ${BASE}/software/run_matrad.sh \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/health_medicine \
        /media/user/data/agenthle/health_medicine/prostate_imrt_matrad_reproduction ${BASE} \
    && find ${BASE} -exec touch -h -d @1779535320 {} +

# Build check, as the agent with a scratch HOME: the task directory carries the one timestamp,
# package versions, python3/octave on PATH, and a small matRad plan (SVDPB, IPOPT, Engel) through
# software/run_matrad.sh with a display server running and DISPLAY set, plus an Octave figure
# printed to PNG, which leaves the task directory untouched.
COPY smoke_test.sh smoke_test.m /tmp/smoke/
RUN test "$(find ${BASE} -printf '%T@\n' | sort -u)" = 1779535320.0000000000 \
    && smoke=$(mktemp -d /tmp/matrad-smoke.XXXXXX) && chown user:user "$smoke" \
    && chmod -R a+rX /tmp/smoke \
    && runuser -u user -- env HOME="$smoke" bash /tmp/smoke/smoke_test.sh ${BASE} "$smoke" /tmp/smoke \
    && rm -rf "$smoke" /tmp/smoke \
    && test "$(find ${BASE} -printf '%T@\n' | sort -u)" = 1779535320.0000000000
