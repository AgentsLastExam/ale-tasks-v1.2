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

# GLM's Fortran runtime: the base has libgd3, libjpeg8, libX11, libgomp1 and libcurl4, which
# glm.bin also links, but not libgfortran.so.5. NetCDF reading (netCDF4 with cftime, which
# 31 of v1.1's 34 configurations imported) and CMA-ES (cma, 12 configurations): v1.1 staged
# them for Python 3.10 in software/python_pkgs, which is not carried over.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libgfortran5 \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip install --no-cache-dir netCDF4==1.7.4 cftime==1.6.5 cma==4.0.0 \
    && for tool in ncinfo nc4tonc3 nc3tonc4; do \
        [ ! -e /opt/python/bin/$tool ] || ln -s /opt/python/bin/$tool /usr/local/bin/$tool; done \
    && chown -R root:root /usr/local

# The v1.1 task directory: input/ (the seeded namelist, observations and forcing) and
# software/ (GLM 3.1.9's binary, MD5 229bd7302c118f377cb54c28178424d7, with the NetCDF/HDF5
# libraries it was built against, v1.1's glm wrapper, and the run wrapper rewritten to run in a
# temporary directory), owned by the agent; the wrappers and the binary are executable
# (v1.1's August staging had dropped those bits). python_glm_env.sh, python_pkgs/,
# requirements.txt and reference.7z are not staged.
ARG BASE=/media/user/data/agenthle/physical_sciences/glm_lake_calibration/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user assets/base/software/ ${BASE}/software/
COPY --chown=user:user glm run_glm_from_input.sh ${BASE}/software/
RUN chmod -R u=rwX,go=rX ${BASE}/input ${BASE}/software \
    && chmod 0755 ${BASE}/software/glm ${BASE}/software/run_glm_from_input.sh ${BASE}/software/bin/glm.bin \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/physical_sciences \
        /media/user/data/agenthle/physical_sciences/glm_lake_calibration ${BASE}

COPY smoke_test.sh /tmp/smoke_test.sh
RUN su user -s /bin/bash -c "HOME=/tmp/smoke-home bash /tmp/smoke_test.sh ${BASE}" \
    && rm -rf /tmp/smoke_test.sh /tmp/smoke-home
