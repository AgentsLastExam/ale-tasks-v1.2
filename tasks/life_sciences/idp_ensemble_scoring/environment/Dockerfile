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

# ---- standard Python packages: identical wherever a Task brings no runtime of its own ----
RUN python -m pip install --no-cache-dir \
        numpy==2.5.4 scipy==1.18.1 pandas==3.1.1 matplotlib==3.11.2 openpyxl==3.1.5 pyyaml==6.0.3
# ---- end of the standard Python packages ----

# The legacy runtime the UCBShift-X pickles need, which v1.1's instruction told the agent to
# install and every v1.1 run downloaded: Python 3.7.12 from conda-forge at /opt/idp-py37, every
# conda package pinned by URL and SHA-256 (python37-linux-64.lock), then the task's eight pins and
# their dependencies from PyPI wheels, hash-locked (python37-requirements.txt): numpy 1.19.0,
# pandas 1.1.0, biopython 1.74, scikit-learn 0.22, joblib 0.17.0, scipy 1.5.4, matplotlib 3.3.0,
# tqdm 4.66.1. micromamba 2.3.3 only installs the lock and is removed with its package cache, so
# no conda, micromamba or uv is left (offline they could only fail); its HOME is scratch. The
# environment is root's, so it stays as built; python3.7 is on PATH, the system python3 stays
# /opt/python.
COPY python37-linux-64.lock python37-requirements.txt /tmp/idp-py37/
RUN curl -fsSL -o /tmp/idp-py37/micromamba.tar.bz2 \
        https://github.com/mamba-org/micromamba-releases/releases/download/2.3.3-0/micromamba-linux-64.tar.bz2 \
    && echo "e7274528ceb9c20d048a428d6c22d7e02e268f8ffb762c4c365422347c8b8ba2  /tmp/idp-py37/micromamba.tar.bz2" | sha256sum -c - \
    && tar -xjf /tmp/idp-py37/micromamba.tar.bz2 -C /tmp/idp-py37 bin/micromamba \
    && HOME=/tmp/idp-py37 MAMBA_ROOT_PREFIX=/tmp/idp-py37/root /tmp/idp-py37/bin/micromamba create -y -q \
        -p /opt/idp-py37 --file /tmp/idp-py37/python37-linux-64.lock \
    && HOME=/tmp/idp-py37 PIP_NO_CACHE_DIR=1 /opt/idp-py37/bin/python -m pip install --no-deps --only-binary :all: \
        --require-hashes -r /tmp/idp-py37/python37-requirements.txt \
    && HOME=/tmp/idp-py37 /opt/idp-py37/bin/python -m pip check \
    && rm -rf /tmp/idp-py37 \
    && chown -R root:root /opt/idp-py37 \
    && ln -s /opt/idp-py37/bin/python3.7 /usr/local/bin/python3.7 \
    && chown -R root:root /usr/local

# Numerical libraries default to the 16 CPUs the Task declares: in a container NumPy's OpenBLAS
# and any OpenMP code size their pools by the host's cores (128 on the build host).
ENV OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16

# The v1.1 task directory: input/ from the v1.1 data release (CSpred with its R0/R1/R2 models and
# static mkdssp 2.0.4, Ensembles, Experimental_Data, xeisd, info.py, cached_cspred.py,
# runtime-requirements.txt), without CSpred/.git (312 MB of upstream history) and the five
# Ensembles/Model*/nul%00 directories (an escaped Windows device name in no protein set), and an
# empty output/. Owned by the agent, directories 0755 and files 0644; mkdssp stays 0644, as in
# v1.1, since the instruction has the agent copy it and make the copy executable. Every path gets
# one modification time, the one v1.1's VM showed for its inputs (2026-06-23 14:48 UTC), where
# Ensembles/ and Model4/ (the reference winner) had another. The inputs come packed in
# input.tar.gz, one file in the asset dataset instead of 40,000, and are unpacked from a bind
# mount in the RUN that sets owners, modes and the date, since changing 12 GB of files in a
# later step would copy them into a second layer. v1.1's encrypted reference archive is not
# staged.
ARG BASE=/media/user/data/agenthle/life_sciences/idp_ensemble_scoring/default
RUN --mount=type=bind,source=assets/default/input.tar.gz,target=/tmp/input.tar.gz \
    install -d -m 0755 ${BASE}/input ${BASE}/output \
    && tar -C ${BASE}/input --no-same-owner --no-same-permissions -xzf /tmp/input.tar.gz \
    && chown -R user:user ${BASE} \
    && chmod -R u=rwX,go=rX ${BASE} \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/life_sciences \
        /media/user/data/agenthle/life_sciences/idp_ensemble_scoring \
    && find /media/user/data/agenthle/life_sciences/idp_ensemble_scoring -exec touch -h -d @1782226080 {} +

# Build check, as the agent with a scratch HOME (smoke_test.py): the pinned versions, the private
# dssp, UCBShift-X and the X-EISD calculators on real conformers against an independent audit's
# values, and the staged inputs with their single timestamp. Nothing is left in /home/user.
COPY smoke_test.py smoke_expected.json /tmp/idp-smoke/
RUN scratch=$(mktemp -d /tmp/idp-smoke.XXXXXX) && chown user:user "$scratch" \
    && runuser -u user -- env HOME="$scratch" PYTHONDONTWRITEBYTECODE=1 \
        /opt/idp-py37/bin/python -B /tmp/idp-smoke/smoke_test.py ${BASE} "$scratch" /tmp/idp-smoke/smoke_expected.json \
    && rm -rf "$scratch" /tmp/idp-smoke \
    && test -z "$(find /home/user ! -user user)" \
    && test "$(find /media/user/data/agenthle/life_sciences/idp_ensemble_scoring -newermt @1782226080 | wc -l)" = 0
