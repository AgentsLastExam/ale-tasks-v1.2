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

# The Task's stack in the same Python: CPU-only PyTorch 2.11.0, which leaptorch imports and
# v1.1's VM had; scikit-image for the named SSIM; imageio and Pillow, with which reconstruct.py
# writes its PNG preview. g++ (with OpenMP) and binutils: v1.1 runs compiled helpers and read
# libleapct.so with strings/objdump.
RUN python -m pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.11.0+cpu \
    && python -m pip install --no-cache-dir scikit-image==0.26.0 imageio==2.38.2 pillow==13.0.0 \
    && apt-get update \
    && apt-get install -y --no-install-recommends g++ binutils make \
    && rm -rf /var/lib/apt/lists/*

# LEAP 1.26's CPU build, system-wide: libleapct.so and its Python wrappers (leapctype, leaptorch
# and the two helper modules), as v1.1 vendored them (env/packages-linux/leap-cpu-torch); the
# wrappers are byte-identical to LLNL/LEAP tag v1.26. Upstream publishes only a CUDA build.
COPY --chown=root:root --chmod=0644 assets/leap/*.py /opt/python/lib/python3.12/site-packages/
COPY --chown=root:root --chmod=0755 assets/leap/libleapct.so /opt/python/lib/python3.12/site-packages/

# LEAP v1.26's source and documentation (LLNL/LEAP at tag v1.26, 0c8846f, without .git),
# read-only: eight v1.1 runs read them online.
COPY --chown=root:root assets/LEAP-1.26/ /opt/LEAP-1.26/
RUN chmod -R u=rwX,go=rX /opt/LEAP-1.26

# The v1.1 task directory with its unchanged input/ and an empty output/, owned by the agent.
# v1.1's software/python wrapper (a relative path, not executable) is left out: the
# instruction names python.
ARG BASE=/media/user/data/agenthle/health_medicine/ct_geometry_calibration_catphan/instance_1
# Create the parent directories of the COPY --chmod targets first: newer BuildKit (Docker 29)
# gives directories that COPY --chmod creates the file mode (0644, not enterable), older
# builders 0755 (AgentsLastExam/orbit#275); listing them makes both builders agree.
RUN install -d -m 0755 -o user -g user /media/user /media/user/data /media/user/data/agenthle \
    /media/user/data/agenthle/health_medicine \
    /media/user/data/agenthle/health_medicine/ct_geometry_calibration_catphan ${BASE}
COPY --chown=user:user --chmod=0644 assets/instance_1/input/ ${BASE}/input/
RUN chmod 0755 ${BASE}/input \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/health_medicine \
        /media/user/data/agenthle/health_medicine/ct_geometry_calibration_catphan ${BASE}

COPY smoke_test.py /tmp/smoke_test.py
RUN su user -s /bin/bash -c "cd /tmp && HOME=/tmp/smoke-home python /tmp/smoke_test.py ${BASE}" \
    && rm -rf /tmp/smoke_test.py /tmp/smoke-home
