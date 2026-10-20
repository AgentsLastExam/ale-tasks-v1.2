FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0 AS r-deps
COPY r-packages.lock.json asset-sources.json fetch-r-sources.py /tmp/
RUN python3 /tmp/fetch-r-sources.py /tmp/r-packages.lock.json /tmp/asset-sources.json /tmp/r-deps

FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
ENV DEBIAN_FRONTEND=noninteractive
RUN sed -i -e 's|http://archive.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20261009T000000Z/|g' \
           -e 's|http://security.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20261009T000000Z/|g' \
           /etc/apt/sources.list \
    && apt-get update -o Acquire::Retries=5 -o Acquire::Check-Valid-Until=false \
    && apt-get install -y -o Acquire::Retries=5 --no-install-recommends curl ca-certificates \
    && curl -fsSL --retry 5 --retry-delay 2 -o /tmp/r-base-core.deb https://cloud.r-project.org/bin/linux/ubuntu/jammy-cran40/r-base-core_4.5.3-1.2204.0_amd64.deb \
    && echo '6f5326c445df9b19d81a626a3cff567ebf5c7b4253771e34a79ec3638a210e05  /tmp/r-base-core.deb' | sha256sum -c - \
    && apt-get install -y -o Acquire::Retries=5 --no-install-recommends /tmp/r-base-core.deb \
        g++ gfortran make libcurl4-openssl-dev libxml2-dev libssl-dev \
        libfontconfig1-dev libharfbuzz-dev libfribidi-dev libfreetype6-dev \
        libpng-dev libtiff5-dev libjpeg-dev zlib1g-dev libbz2-dev liblzma-dev \
        libv8-dev libicu-dev \
    && rm -rf /var/lib/apt/lists/* /tmp/r-base-core.deb
RUN apt-get update -o Acquire::Retries=5 -o Acquire::Check-Valid-Until=false \
    && apt-get install -y -o Acquire::Retries=5 --no-install-recommends libblas-dev liblapack-dev \
    && rm -rf /var/lib/apt/lists/*
COPY r-packages.lock.json install-r-packages.py /tmp/
RUN --mount=type=bind,from=r-deps,source=/tmp/r-deps/r-src,target=/tmp/r-src,readonly \
    python3 /tmp/install-r-packages.py /tmp/r-packages.lock.json /tmp/r-src 0 20
RUN --mount=type=bind,from=r-deps,source=/tmp/r-deps/r-src,target=/tmp/r-src,readonly \
    python3 /tmp/install-r-packages.py /tmp/r-packages.lock.json /tmp/r-src 20 35
RUN --mount=type=bind,from=r-deps,source=/tmp/r-deps/r-src,target=/tmp/r-src,readonly \
    --mount=type=bind,from=r-deps,source=/tmp/r-deps/v8,target=/tmp/v8-source,readonly \
    echo '85de4fda7c5dde682792a54572fa03108479fe0b84762d2b1d5beef675577493  /tmp/v8-source/v8-rocky-8-amd64.tar.gz' | sha256sum -c - \
    && tar -xzf /tmp/v8-source/v8-rocky-8-amd64.tar.gz -C /tmp \
    && V8_PKG_CFLAGS='-I/tmp/v8/include' V8_PKG_LIBS='-L/tmp/v8/lib -lv8_monolith' \
       python3 /tmp/install-r-packages.py /tmp/r-packages.lock.json /tmp/r-src 35 48 \
    && rm -rf /tmp/v8
RUN --mount=type=bind,from=r-deps,source=/tmp/r-deps/r-src,target=/tmp/r-src,readonly \
    python3 /tmp/install-r-packages.py /tmp/r-packages.lock.json /tmp/r-src 48 60
RUN --mount=type=bind,from=r-deps,source=/tmp/r-deps/r-src,target=/tmp/r-src,readonly \
    python3 /tmp/install-r-packages.py /tmp/r-packages.lock.json /tmp/r-src 60 72 \
    && rm /tmp/install-r-packages.py /tmp/r-packages.lock.json
COPY r-packages.lock.json /tmp/r-packages-verify.json
RUN for package in Matrix lattice survival; do \
      mv "/usr/local/lib/R/site-library/$package" /usr/lib/R/library/; \
    done \
    && Rscript --vanilla -e 'p <- jsonlite::fromJSON("/tmp/r-packages-verify.json")$packages; for (i in seq_len(nrow(p))) { actual <- packageDescription(p$name[i], fields="Version"); if (!identical(actual, p$version[i])) stop(p$name[i], ": expected ", p$version[i], ", got ", actual) }' \
    && rm /tmp/r-packages-verify.json
COPY --chown=user:user assets/input/ /home/user/healthcare_sap_group_sequential_nsclc/base/input/
RUN mkdir -p /home/user/healthcare_sap_group_sequential_nsclc/base/output \
    && chown -R user:user /home/user/healthcare_sap_group_sequential_nsclc \
    && Rscript --vanilla -e 'for (p in c("gsDesign", "rpact", "survival", "ggplot2", "rmarkdown", "jsonlite", "png")) stopifnot(requireNamespace(p, quietly=TRUE))'
