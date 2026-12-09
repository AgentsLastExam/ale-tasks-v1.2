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

# What v1.1's R 4.3.2 links against (ldd of libR.so, modules/ and every package .so in its
# image): OpenBLAS 0.3.20 (pthread build, also libblas.so.3 and liblapack.so.3 through the
# alternatives), gfortran/OpenMP runtimes, readline, PCRE2, xz, bzip2, zlib, TIRPC, ICU 70,
# Kerberos and libcurl (the internet module). TeX Live 2021 as v1.1's image had it: two of its
# full-score runs wrote report.pdf with pdflatex (geometry, booktabs, amsmath, graphicx, float,
# caption, hyperref). bsdextrautils for column(1), which v1.1's VM had.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libopenblas0-pthread=0.3.20+ds-1 libopenblas0=0.3.20+ds-1 \
        libgfortran5 libgomp1 libquadmath0 libreadline8 libpcre2-8-0 liblzma5 libbz2-1.0 \
        zlib1g libtirpc3 libicu70 libgssapi-krb5-2 libcurl4 libtinfo6 \
        texlive-base=2021.20220204-1 texlive-latex-base=2021.20220204-1 \
        texlive-latex-recommended=2021.20220204-1 texlive-latex-extra=2021.20220204-1 \
        texlive-fonts-recommended=2021.20220204-1 texlive-science=2021.20220204-1 \
        texlive-xetex=2021.20220204-1 latexmk lmodern ghostscript bsdextrautils \
    && rm -rf /var/lib/apt/lists/* \
    && test "$(readlink -f /usr/lib/x86_64-linux-gnu/libopenblas.so.0)" \
        = /usr/lib/x86_64-linux-gnu/openblas-pthread/libopenblasp-r0.3.20.so \
    && test "$(readlink -f /usr/lib/x86_64-linux-gnu/libblas.so.3)" \
        = /usr/lib/x86_64-linux-gnu/openblas-pthread/libblas.so.3

# R 4.3.2 with the Task's 42-package closure (lmtp 1.4.2, SuperLearner 2.0-40, data.table
# 1.18.2.1, ...): v1.1's compiled /opt/R/4.3.2 tree, exported unchanged from
# agentslastexam/ale-ubuntu22-docker:v1.1 (data.table 1.18.2.1 does not build against R 4.3.2,
# so the closure cannot be rebuilt from source). Root's; R and Rscript on PATH are this R, the
# only one on the machine.
COPY assets/R-4.3.2-v11-opt-tree.tar.xz /tmp/R-4.3.2.tar.xz
RUN echo "e3aa75ac37d0712c8323a5b9eb68ed1a3d5f5ea1d93b7bf60ce9e9f882f38eff  /tmp/R-4.3.2.tar.xz" | sha256sum -c - \
    && mkdir -p /opt/R \
    && tar -xJf /tmp/R-4.3.2.tar.xz --no-same-owner -C /opt/R \
    && rm /tmp/R-4.3.2.tar.xz \
    && chown -R root:root /opt/R \
    && chmod -R go-w /opt/R \
    && ln -s /opt/R/4.3.2/bin/R /usr/local/bin/R \
    && ln -s /opt/R/4.3.2/bin/Rscript /usr/local/bin/Rscript

# The contract's runtime: one BLAS/OpenMP thread (data.table follows OMP_NUM_THREADS), locale C,
# UTC. parallel::detectCores() reports the Host's cores; MC_CORES gives mclapply the 4 CPUs the
# Task declares as its default, the contract's maximum of four processes.
ENV OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1 MC_CORES=4 TZ=UTC

# The verifier runs on this image and reruns the submitted R scripts as this account. Its uid
# is fixed and far from the usual system and user ranges: the rerun caps the account's processes
# (RLIMIT_NPROC at 1024), which the kernel counts per uid across all containers on the host, so a
# system-assigned uid shared with other images' accounts could make the cap refuse the rerun.
RUN groupadd --system --gid 62817 rerun \
    && useradd --system --uid 62817 --gid 62817 --no-create-home --home-dir /nonexistent \
        --shell /usr/sbin/nologin rerun

# The v1.1 task directory: input/ from the v1.1 data release (assets/), with
# SCIENTIFIC_CONTRACT.md's runtime sentence corrected (overrides/); README_output.md, a
# byte-identical copy of the contract, is left out. Owned by the agent, directories 0755, files
# 0644, and an empty output/. Every file and directory gets one timestamp (the v1.1 snapshot's
# date): COPY keeps each source file's, which would mark the corrected file.
ARG BASE=/media/user/data/agenthle/health_medicine/ltmle_targeted_bootstrap_simulation_study/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN printf '%s\n' \
        "a5549b6c66309286e2a5051cd6b947b44190965b4a163eebbb93d3662af046f1  ${BASE}/input/LTMLE_Targeted_Bootstrap_Task_INPUT/01_data_generation_longitudinal.R" \
        "099cc854f88602b4d5b08a9177a8c88eef4902d932a845d59cba48ed7ab16561  ${BASE}/input/public_benchmark/study_plan_public.csv" \
        "2585761e77dc0692e61a19dc68ee460a4d7afa30f9bc7078b3af04046fdbd694  ${BASE}/input/public_benchmark/study_plan_public.json" \
        "ecdf0e37f7f0a61087f5da9299fc67b882f36e2e6f0ba4f28b1c508610cebed7  ${BASE}/input/public_benchmark/reference_summary.csv" \
        "5c4384dfc2e0e18de9d038771103531bb0c1bc3ab0e93fe11bec9912b2934b16  ${BASE}/input/public_benchmark/runtime_manifest.json" \
        | sha256sum -c - \
    && rm ${BASE}/input/public_benchmark/README_output.md \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/health_medicine \
        /media/user/data/agenthle/health_medicine/ltmle_targeted_bootstrap_simulation_study ${BASE} \
    && chmod 0755 /media/user /media/user/data /media/user/data/agenthle \
        /media/user/data/agenthle/health_medicine \
        /media/user/data/agenthle/health_medicine/ltmle_targeted_bootstrap_simulation_study \
    && find ${BASE} -type d -exec chmod 0755 {} + \
    && find ${BASE} -type f -exec chmod 0644 {} + \
    && find ${BASE} -exec touch -h -d @1793059200 {} +

# Build check, as the agent with a scratch HOME and no network use: R 4.3.2 on OpenBLAS 0.3.20,
# every package at its manifest version, the 18 lmtp fingerprints, lmtp_tmle on a small DGP
# draw under mclapply forks, R's pdf() device and pdflatex with the packages v1.1's runs used;
# then every input file and directory still has the one timestamp.
COPY smoke_test.sh /tmp/smoke_test.sh
RUN smoke=$(mktemp -d) && chown user:user "$smoke" \
    && runuser -u user -- env HOME="$smoke" TMPDIR="$smoke" bash /tmp/smoke_test.sh ${BASE} \
    && rm -rf "$smoke" /tmp/smoke_test.sh \
    && test -z "$(find /home/user ! -user user)" \
    && test "$(find ${BASE}/input -printf '%T@\n' | sort -u)" = 1793059200.0000000000
