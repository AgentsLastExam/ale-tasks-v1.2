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

# RDKit 2026.03.1 as the PyPI manylinux wheel, the build the reference was computed with (the
# Windows wheel of the same release differs in the last digits), and psutil, which v1.1 runs used
# to watch their worker pools. Neither ships a console script. v1.1's PATH Python had neither
# RDKit, pandas nor matplotlib, and 32 of its runs installed them from PyPI. Pillow 11.3.0, six
# 1.17.0 and python-xlib 0.33 are what base 0.1.1's /opt/python carried and 0.1.3's no longer does:
# matplotlib's plots and the verifier's PNG checks keep the Pillow this Task was accepted with.
RUN python -m pip install --no-cache-dir rdkit==2026.3.1 psutil==7.2.2 \
        pillow==11.3.0 six==1.17.0 python-xlib==0.33 \
    && python -m pip check

# Numerical libraries use the 4 CPUs the Task declares, not the host's cores.
ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4

# The v1.1 task directory: input/ from the v1.1 data release (the QM9 archive, the exclusion IDs
# and v1.1's survey_protocol.json), with this rebuild's survey_protocol.json from overrides/, and
# an empty output/. v1.1's reference.7z is left out. Owned by the agent, directories 0755 and
# files 0644.
ARG BASE=/media/user/data/agenthle/physical_sciences/qm9_mmff94_forcefield_survey_1/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN chmod -R u=rwX,go=rX ${BASE} \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/physical_sciences \
        /media/user/data/agenthle/physical_sciences/qm9_mmff94_forcefield_survey_1 ${BASE}

# Build check, as the agent with a scratch HOME: RDKit's version, one Phase 1 and one Phase 2
# molecule reproducing the manylinux numerics bit for bit, the archive streamed in full, and a
# headless matplotlib plot.
COPY smoke_test.py /tmp/smoke_test.py
RUN smoke=$(mktemp -d) && chown user:user "$smoke" \
    && runuser -u user -- env HOME="$smoke" python3 /tmp/smoke_test.py ${BASE}/input "$smoke" \
    && rm -rf "$smoke" /tmp/smoke_test.py
