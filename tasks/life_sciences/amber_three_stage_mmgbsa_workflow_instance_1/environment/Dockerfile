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

# AmberTools 23.6 from conda-forge (build cuda_None_nompi_py312h3fa95ad_106: CPU, no MPI) at
# /opt/ambertools-23, the AMBERHOME the task's software/run_ambertools.sh wrapper sources. Every
# package is pinned by URL and MD5 in the explicit lock. It brings its own Python 3.12 (with
# ParmEd, NumPy and SciPy) inside AMBERHOME for MMPBSA.py; AMBERHOME/bin is not on PATH, so the
# agent's python3 stays /opt/python. Same cpptraj (6.18.1) and MMPBSA.py (14.0) as v1.1's VM.
# micromamba 2.3.3 only installs the lock and is removed with its package cache; its HOME is
# scratch, so nothing lands in the agent's home.
COPY ambertools-23.6-linux-64.lock /tmp/ambertools.lock
RUN curl -fsSL -o /tmp/micromamba.tar.bz2 \
        https://github.com/mamba-org/micromamba-releases/releases/download/2.3.3-0/micromamba-linux-64.tar.bz2 \
    && echo "e7274528ceb9c20d048a428d6c22d7e02e268f8ffb762c4c365422347c8b8ba2  /tmp/micromamba.tar.bz2" | sha256sum -c - \
    && mkdir /tmp/mm && tar -xjf /tmp/micromamba.tar.bz2 -C /tmp/mm bin/micromamba \
    && HOME=/tmp/mm MAMBA_ROOT_PREFIX=/tmp/mm/root /tmp/mm/bin/micromamba create -y -q \
        -p /opt/ambertools-23 --file /tmp/ambertools.lock \
    && rm -rf /tmp/mm /tmp/micromamba.tar.bz2 /tmp/ambertools.lock \
    && chown -R root:root /opt/ambertools-23 \
    && test -x /opt/ambertools-23/bin/tleap && test -x /opt/ambertools-23/bin/sander \
    && test -x /opt/ambertools-23/bin/mmpbsa_py_energy

# ShellCheck, which v1.1's VM had and three v1.1 runs used to lint their SLURM scripts.
RUN apt-get update \
    && apt-get install -y --no-install-recommends shellcheck=0.8.0-2 \
    && rm -rf /var/lib/apt/lists/*

# Numerical libraries use the 4 CPUs the Task declares: cpptraj, sander and mmpbsa_py_energy are
# OpenMP builds and NumPy uses OpenBLAS, and in a container each sized its pool by the host's
# cores (128 threads per process on the audit host; four such workers under a pids limit died
# with pthread_create failures).
ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4

# The v1.1 task directory: input/ and software/ from the v1.1 data release, with this rebuild's
# software/README.txt (overrides/: "this CPU machine" for "this CPU VM"), and an empty output/.
# v1.1's reference.7z is left out. Owned by the agent, directories 0755, files 0644, the wrapper 0755.
ARG BASE=/media/user/data/agenthle/life_sciences/amber_three_stage_mmgbsa_workflow_instance_1/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user assets/base/software/ ${BASE}/software/
COPY --chown=user:user overrides/ ${BASE}/
RUN chmod -R u=rwX,go=rX ${BASE} \
    && chmod 0755 ${BASE}/software/run_ambertools.sh \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/life_sciences \
        /media/user/data/agenthle/life_sciences/amber_three_stage_mmgbsa_workflow_instance_1 ${BASE}

# Build check, as the agent with a scratch HOME and no network use: versions, the LEaP build of
# the staged PDB (15,228 atoms, the trajectory's count), the ante-MMPBSA split, and a one-frame
# MMPBSA.py run on the staged trajectory with both GB backends (frame 1: -59.7460 and -59.7245).
COPY smoke_test.sh /tmp/smoke_test.sh
RUN smoke=$(mktemp -d /tmp/amber-smoke.XXXXXX) && chown user:user "$smoke" \
    && runuser -u user -- env HOME="$smoke" bash /tmp/smoke_test.sh ${BASE} "$smoke" \
    && rm -rf "$smoke" /tmp/smoke_test.sh
