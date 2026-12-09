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

# R 4.5.3 with the versions v1.1's image had: MASS 7.3-65 (glmmPQL) and nlme 3.1-169 from
# CRAN's Ubuntu repository (lattice, which nlme needs, at the last series built for R 4.5); dplyr 1.2.1 and jsonlite 2.0.0 from Posit's dated snapshot
# (v1.1 had dplyr 1.1.4; the base-R calibration case reaches the same estimates without dplyr).
# splines ships with R. Rscript is on PATH.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates gnupg curl \
    && curl -fsSL https://cloud.r-project.org/bin/linux/ubuntu/marutter_pubkey.asc \
        | gpg --dearmor -o /usr/share/keyrings/cran.gpg \
    && echo "deb [signed-by=/usr/share/keyrings/cran.gpg] https://cloud.r-project.org/bin/linux/ubuntu jammy-cran40/" \
        > /etc/apt/sources.list.d/cran.list \
    && apt-get update \
    && apt-get install -y --no-install-recommends \
        r-base-core=4.5.3-1.2204.0 r-base-dev=4.5.3-1.2204.0 \
        r-cran-mass=7.3-65-1.2204.0 r-cran-nlme=3.1.169-1.2204.0 r-cran-lattice=0.22-9-1.2204.0 \
    && apt-mark hold r-base-core r-base-dev r-cran-mass r-cran-nlme r-cran-lattice \
    && rm -rf /var/lib/apt/lists/*
RUN Rscript -e 'install.packages(c("dplyr", "jsonlite"), repos = "https://packagemanager.posit.co/cran/__linux__/jammy/2026-08-01", lib = .Library)' \
    && Rscript -e 'stopifnot(packageVersion("MASS") == "7.3.65", packageVersion("nlme") == "3.1.169"); \
        for (p in c("MASS", "nlme", "splines", "dplyr", "jsonlite")) library(p, character.only = TRUE); \
        cat(R.version.string, "dplyr", format(packageVersion("dplyr")), "jsonlite", format(packageVersion("jsonlite")), "\n")'

# The v1.1 task directory: input/ from the v1.1 data release, owned by the agent, with this
# rebuild's corrected task_prompt.md (overrides/), directories 0755 and files 0644. v1.1's
# software/README.txt described a software/Rscript link and an installer that the release never
# had, and is left out.
ARG BASE=/media/user/data/agenthle/health_medicine/public_health_mask_mandate_ratio/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN chmod -R u=rwX,go=rX ${BASE} \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/health_medicine \
        /media/user/data/agenthle/health_medicine/public_health_mask_mandate_ratio ${BASE}
