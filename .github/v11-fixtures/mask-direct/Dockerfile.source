# Experimental source-built replacement for the VM-derived R runtime.
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0 AS runtime
ENV DEBIAN_FRONTEND=noninteractive
COPY install-source-r-runtime.sh /tmp/
RUN /bin/sh /tmp/install-source-r-runtime.sh && rm /tmp/install-source-r-runtime.sh

FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0 AS sources
COPY source-r-packages.lock.json fetch-r-sources.py /tmp/
RUN python3 /tmp/fetch-r-sources.py /tmp/source-r-packages.lock.json /tmp/r-src

FROM runtime AS build
RUN apt-get update -o Acquire::Check-Valid-Until=false \
    && apt-get install -y --no-install-recommends g++ gfortran make libblas-dev liblapack-dev \
    && rm -rf /var/lib/apt/lists/*
COPY source-r-packages.lock.json install-source-r-packages.py /tmp/
RUN --mount=type=bind,from=sources,source=/tmp/r-src,target=/tmp/r-src,readonly \
    python3 /tmp/install-source-r-packages.py /tmp/source-r-packages.lock.json /tmp/r-src /tmp/mask-r-recommended

FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
ENV DEBIAN_FRONTEND=noninteractive
COPY install-source-r-runtime.sh /tmp/
RUN /bin/sh /tmp/install-source-r-runtime.sh && rm /tmp/install-source-r-runtime.sh
COPY --from=build /usr/local/lib/R/site-library/ /usr/local/lib/R/site-library/
COPY --from=build /tmp/mask-r-recommended/ /usr/lib/R/library/
COPY source-r-packages.lock.json /tmp/source-r-packages.lock.json
RUN Rscript --vanilla -e 'p <- jsonlite::fromJSON("/tmp/source-r-packages.lock.json")$packages; for (i in seq_len(nrow(p))) { actual <- packageDescription(p$name[i], fields="Version"); if (!identical(actual, p$version[i])) stop(p$name[i], ": ", actual); stopifnot(requireNamespace(p$name[i], quietly=TRUE)) }' \
    && rm /tmp/source-r-packages.lock.json
COPY --chown=user:user assets/input/ /home/user/public_health_mask_mandate_ratio/base/input/
COPY --chown=user:user assets/software/ /home/user/public_health_mask_mandate_ratio/base/software/
RUN mkdir -p /home/user/public_health_mask_mandate_ratio/base/output \
    && ln -s /usr/bin/Rscript /home/user/public_health_mask_mandate_ratio/base/software/Rscript \
    && chown -R user:user /home/user/public_health_mask_mandate_ratio/base
