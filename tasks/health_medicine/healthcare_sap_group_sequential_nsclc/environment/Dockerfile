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

# R 4.5.3, the version v1.1's runs printed, from CRAN's Ubuntu repository, with its compilers
# and the system libraries the R packages below build against (cairo comes with r-base-core,
# so png(type = "cairo") works headless).
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates gnupg curl \
    && curl -fsSL https://cloud.r-project.org/bin/linux/ubuntu/marutter_pubkey.asc \
        | gpg --dearmor -o /usr/share/keyrings/cran.gpg \
    && echo "deb [signed-by=/usr/share/keyrings/cran.gpg] https://cloud.r-project.org/bin/linux/ubuntu jammy-cran40/" \
        > /etc/apt/sources.list.d/cran.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
        r-base-core=4.5.3-1.2204.0 r-base-dev=4.5.3-1.2204.0 \
        libcurl4-openssl-dev libxml2-dev libssl-dev libfontconfig1-dev libharfbuzz-dev \
        libfribidi-dev libfreetype6-dev libpng-dev libtiff5-dev libjpeg-dev zlib1g-dev \
        libbz2-dev liblzma-dev libicu-dev \
    && apt-mark hold r-base-core r-base-dev \
    && rm -rf /var/lib/apt/lists/*

# v1.1's R package closure (the release VM's 72 packages: gsDesign 3.9.0 with gt -> juicyjuice
# -> V8, rpact 4.4.0, ggplot2 4.0.2, survival 3.8-6, scales, glue, png, knitr, rmarkdown,
# jsonlite 2.0.0 and their dependencies) plus mvtnorm 1.3-6, statmod 1.5.1 and gridExtra 2.3,
# which v1.1 runs used (17, 4 and 4 runs). Built from hash-checked source archives in lock
# order, in a few layers so a failure does not repeat the whole build.
COPY r/ /tmp/r/
ENV MAKEFLAGS=-j8
RUN python3 /tmp/r/install_r_packages.py /tmp/r/r-packages.lock.json 0 20
RUN python3 /tmp/r/install_r_packages.py /tmp/r/r-packages.lock.json 20 36
RUN python3 /tmp/r/install_r_packages.py /tmp/r/r-packages.lock.json 36 48
RUN python3 /tmp/r/install_r_packages.py /tmp/r/r-packages.lock.json 48 60
RUN python3 /tmp/r/install_r_packages.py /tmp/r/r-packages.lock.json 60 75
ENV MAKEFLAGS=
COPY smoke_test.R /tmp/smoke_test.R
RUN Rscript --vanilla /tmp/smoke_test.R /tmp/r/r-packages.lock.json && rm -rf /tmp/r /tmp/smoke_test.R

# The v1.1 task directory: input/ from the v1.1 data release, owned by the agent, with this
# rebuild's task_instructions.md (overrides/). v1.1's reference archive is not staged.
ARG BASE=/media/user/data/agenthle/health_medicine/healthcare_sap_group_sequential_nsclc/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/health_medicine \
        /media/user/data/agenthle/health_medicine/healthcare_sap_group_sequential_nsclc ${BASE}
