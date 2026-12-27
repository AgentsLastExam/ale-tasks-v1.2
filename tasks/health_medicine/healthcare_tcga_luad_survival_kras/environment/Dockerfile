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

# R 4.5.3 from CRAN's Ubuntu repository, as public_health_mask_mandate_ratio installs it (MASS,
# nlme and lattice come with it). Rscript is on PATH.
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

# The R packages v1.1's runs used, at their versions (survival 3.8-6, jsonlite 2.0.0, ggplot2 4.0.2,
# survminer 0.5.2, data.table 1.18.2.1, readr 2.2.0), from Posit's 2026-03-15 binary snapshot into
# the system library; dplyr is that snapshot's 1.2.0 (v1.1's runs had 1.1.4). TCGAbiolinks is not
# installed: the data are staged, and its GDCprepare calls the GDC API even on local files.
# The user agent names R's version and platform, which Posit needs to serve Linux binaries.
RUN Rscript -e 'options(HTTPUserAgent = sprintf("R/%s R (%s)", getRversion(), \
            paste(getRversion(), R.version["platform"], R.version["arch"], R.version["os"]))); \
        install.packages(c("survival", "jsonlite", "ggplot2", "survminer", "data.table", "dplyr", "readr"), \
            repos = "https://packagemanager.posit.co/cran/__linux__/jammy/2026-03-15", lib = .Library, Ncpus = 4)' \
    && Rscript -e 'want <- c(survival = "3.8.6", jsonlite = "2.0.0", ggplot2 = "4.0.2", survminer = "0.5.2", \
            data.table = "1.18.2.1", dplyr = "1.2.0", readr = "2.2.0"); \
        for (p in names(want)) { library(p, character.only = TRUE); \
            stopifnot(packageVersion(p) == want[[p]]) }; \
        stopifnot(capabilities("cairo"), capabilities("png")); \
        cat(R.version.string, paste(names(want), sapply(names(want), function(p) format(packageVersion(p)))), "\n")'

# statsmodels for a Python cross-check route (one v1.1 run used it); Pillow comes with matplotlib.
RUN python -m pip install --no-cache-dir statsmodels==0.14.6 \
    && python -m pip check

# Numerical libraries, data.table and parallel::mclapply use the 4 CPUs the Task declares, not
# the Host's cores that parallel::detectCores() and os.cpu_count() report.
ENV OMP_NUM_THREADS=4 OMP_THREAD_LIMIT=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 \
    R_DATATABLE_NUM_THREADS=4 MC_CORES=4

# The verifier runs on this image and reruns the submitted analysis.R as this account.
RUN useradd --system --user-group --no-create-home --home-dir /nonexistent \
        --shell /usr/sbin/nologin reproducer

# The task directory. input/gdc_dr46/ is the GDC Data Release 46 snapshot of TCGA-LUAD (assets/: the
# raw /files and /cases API responses, /status, and the 601 STAR-Counts files as
# star_counts/<file_id>/<file_name>), copied from a build-only mount so that ownership and modes are
# set in the same layer; every STAR-Counts file is checked against the md5 and size in the /files
# metadata. overrides/ holds the rewritten task texts, software notes and the snapshot's README.txt
# (the API queries). Owned by the agent, directories 0755 and files 0644, with an empty output/.
ARG BASE=/media/user/data/agenthle/health_medicine/healthcare_tcga_luad_survival_kras/base
COPY check_inputs.py smoke_test.R /tmp/build/
RUN --mount=type=bind,source=assets/base/input/gdc_dr46,target=/tmp/gdc_dr46 \
    install -d ${BASE}/input \
    && cp -r /tmp/gdc_dr46 ${BASE}/input/gdc_dr46 \
    && printf '%s\n' \
        "2e286099bf8c98734dc6a8da275408ec  ${BASE}/input/gdc_dr46/cases_clinical.json" \
        "22237519d6bf2d07943d488f125f764e  ${BASE}/input/gdc_dr46/files_star_counts.json" \
        "640fe6f477133605daf282b48b4a3ed8  ${BASE}/input/gdc_dr46/status.json" \
        | md5sum -c - \
    && python3 -I /tmp/build/check_inputs.py ${BASE}/input/gdc_dr46 \
    && chown -R user:user ${BASE} \
    && find ${BASE} -type d -exec chmod 0755 {} + \
    && find ${BASE} -type f -exec chmod 0644 {} +
COPY --chown=user:user overrides/ ${BASE}/
RUN install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/health_medicine \
        /media/user/data/agenthle/health_medicine/healthcare_tcga_luad_survival_kras ${BASE} \
    && chmod 0755 /media/user /media/user/data /media/user/data/agenthle \
        /media/user/data/agenthle/health_medicine \
        /media/user/data/agenthle/health_medicine/healthcare_tcga_luad_survival_kras \
    && find ${BASE} -path ${BASE}/input/gdc_dr46 -prune -o -type d -exec chmod 0755 {} + \
    && find ${BASE} -path ${BASE}/input/gdc_dr46 -prune -o -type f -exec chmod 0644 {} + \
    && chmod 0755 ${BASE}/input/gdc_dr46 && chmod 0644 ${BASE}/input/gdc_dr46/README.txt

# Build check, as the agent with a scratch HOME and no network: the R packages load, a Cox model,
# cox.zph and a survminer Kaplan-Meier PNG on the cairo device work, one staged STAR-Counts file and
# the clinical JSON read, Python imports statsmodels and Pillow, and the reference analysis (a copy
# of solution/analysis.R, bound for this step only) reproduces the 486-patient cohort
# with 177 events from the staged data; its outputs are deleted, so output/ starts empty.
RUN --network=none --mount=type=bind,source=reference_check.R,target=/tmp/reference_check.R \
    smoke=$(mktemp -d) && chown user:user "$smoke" \
    && runuser -u user -- env HOME="$smoke" TMPDIR="$smoke" Rscript /tmp/build/smoke_test.R ${BASE} "$smoke" \
    && runuser -u user -- env HOME="$smoke" python3 -c 'import statsmodels, PIL, numpy, scipy, pandas; from PIL import Image; im = Image.open("'"$smoke"'/km.png"); assert im.size[0] >= 320, im.size; print("statsmodels", statsmodels.__version__, "Pillow", PIL.__version__, im.size)' \
    && (cd "$smoke" && runuser -u user -- env HOME="$smoke" TMPDIR="$smoke" Rscript /tmp/reference_check.R) \
    && test "$(wc -l < ${BASE}/output/cohort.csv)" -eq 487 \
    && grep -q '"n_events": 177' ${BASE}/output/cox_results.json \
    && rm -rf "$smoke" /tmp/build ${BASE}/output/* \
    && test -z "$(ls -A ${BASE}/output)" \
    && test -z "$(find /home/user ! -user user)"
