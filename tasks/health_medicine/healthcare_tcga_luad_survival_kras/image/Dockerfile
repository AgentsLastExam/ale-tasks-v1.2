FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
ENV DEBIAN_FRONTEND=noninteractive
# Use the snapshot's signed indexes to pin package versions and hashes. Fetch
# packages from the archive mirror first, falling back to the snapshot for
# superseded versions; restore the original snapshot source afterwards.
RUN sed -i -e 's|http://archive.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20260918T000000Z/|g' \
           -e 's|http://security.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20260918T000000Z/|g' \
           /etc/apt/sources.list \
    && for attempt in 1 2 3 4 5; do \
         if apt-get update -o Acquire::Check-Valid-Until=false -o APT::Update::Error-Mode=any; then break; fi; \
         if [ "$attempt" -eq 5 ]; then exit 1; fi; sleep "$((attempt * 10))"; \
       done \
    && sed -i 's|https://snapshot.ubuntu.com/ubuntu/20260918T000000Z/|https://archive.ubuntu.com/ubuntu/|g' /etc/apt/sources.list \
    && for f in /var/lib/apt/lists/snapshot.ubuntu.com_ubuntu_20260918T000000Z_*; do \
         test -f "$f" || continue; name=${f##*/}; mv "$f" "/var/lib/apt/lists/archive.ubuntu.com_ubuntu_${name#snapshot.ubuntu.com_ubuntu_20260918T000000Z_}"; \
       done \
    && use_snapshot() { \
         sed -i 's|https://archive.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20260918T000000Z/|g' /etc/apt/sources.list \
         && for f in /var/lib/apt/lists/archive.ubuntu.com_ubuntu_*; do \
              test -f "$f" || continue; name=${f##*/}; mv "$f" "/var/lib/apt/lists/snapshot.ubuntu.com_ubuntu_20260918T000000Z_${name#archive.ubuntu.com_ubuntu_}"; \
            done; \
       } \
    && ( apt-get install -y --no-install-recommends curl ca-certificates \
         || ( use_snapshot && apt-get install -y --no-install-recommends curl ca-certificates ) ) \
    && curl -fsSL -o /tmp/r-base-core.deb https://cloud.r-project.org/bin/linux/ubuntu/jammy-cran40/r-base-core_4.5.3-1.2204.0_amd64.deb \
    && echo '6f5326c445df9b19d81a626a3cff567ebf5c7b4253771e34a79ec3638a210e05  /tmp/r-base-core.deb' | sha256sum -c - \
    && set -- /tmp/r-base-core.deb \
         g++ gfortran make pkg-config cmake libnlopt-dev libblas-dev liblapack-dev \
         libcurl4-openssl-dev libxml2-dev libssl-dev libfontconfig1-dev \
         libharfbuzz-dev libfribidi-dev libfreetype6-dev libpng-dev libtiff5-dev \
         libjpeg-dev zlib1g-dev libbz2-dev liblzma-dev libgsl27 libudunits2-0 \
         libgit2-dev libglu1-mesa-dev libxt-dev libv8-dev libicu-dev \
    && ( apt-get install -y --no-install-recommends "$@" \
         || ( use_snapshot && apt-get install -y --no-install-recommends "$@" ) ) \
    && sed -i 's|https://archive.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20260918T000000Z/|g' /etc/apt/sources.list \
    && rm -rf /var/lib/apt/lists/* /tmp/r-base-core.deb
COPY r-packages.lock.json install-r-packages.py /tmp/
RUN --mount=type=bind,source=assets/r-src,target=/tmp/r-src,readonly \
    python3 /tmp/install-r-packages.py /tmp/r-packages.lock.json /tmp/r-src 0 20
RUN --mount=type=bind,source=assets/r-src,target=/tmp/r-src,readonly \
    python3 /tmp/install-r-packages.py /tmp/r-packages.lock.json /tmp/r-src 20 40
RUN --mount=type=bind,source=assets/r-src,target=/tmp/r-src,readonly \
    python3 /tmp/install-r-packages.py /tmp/r-packages.lock.json /tmp/r-src 40 60
RUN --mount=type=bind,source=assets/r-src,target=/tmp/r-src,readonly \
    python3 /tmp/install-r-packages.py /tmp/r-packages.lock.json /tmp/r-src 60 80
RUN --mount=type=bind,source=assets/r-src,target=/tmp/r-src,readonly \
    python3 /tmp/install-r-packages.py /tmp/r-packages.lock.json /tmp/r-src 80 100
RUN --mount=type=bind,source=assets/r-src,target=/tmp/r-src,readonly \
    python3 /tmp/install-r-packages.py /tmp/r-packages.lock.json /tmp/r-src 100 120
RUN --mount=type=bind,source=assets/r-src,target=/tmp/r-src,readonly \
    python3 /tmp/install-r-packages.py /tmp/r-packages.lock.json /tmp/r-src 120 140
RUN --mount=type=bind,source=assets/r-src,target=/tmp/r-src,readonly \
    python3 /tmp/install-r-packages.py /tmp/r-packages.lock.json /tmp/r-src 140 152 \
    && Rscript --vanilla -e 'p <- jsonlite::fromJSON("/tmp/r-packages.lock.json")$packages; for (i in seq_len(nrow(p))) { actual <- packageDescription(p$name[i], fields="Version"); if (!identical(actual, p$version[i])) stop(p$name[i], ": expected ", p$version[i], ", got ", actual) }' \
    && rm /tmp/install-r-packages.py /tmp/r-packages.lock.json
COPY --chown=user:user assets/input/ /home/user/healthcare_tcga_luad_survival_kras/base/input/
COPY --chown=user:user assets/software/ /home/user/healthcare_tcga_luad_survival_kras/base/software/
RUN mkdir -p /home/user/healthcare_tcga_luad_survival_kras/base/output \
      /media/user/data/agenthle/health_medicine/healthcare_tcga_luad_survival_kras \
    && ln -s /home/user/healthcare_tcga_luad_survival_kras/base \
      /media/user/data/agenthle/health_medicine/healthcare_tcga_luad_survival_kras/base \
    && chown -R user:user /home/user/healthcare_tcga_luad_survival_kras \
    && Rscript --vanilla -e 'for (p in c("TCGAbiolinks", "survival", "jsonlite", "httr", "data.table", "ggplot2", "survminer", "SummarizedExperiment")) stopifnot(requireNamespace(p, quietly=TRUE))'
