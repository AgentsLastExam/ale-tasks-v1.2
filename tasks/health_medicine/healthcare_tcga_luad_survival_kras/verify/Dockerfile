FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
RUN apt-get update \
    && apt-get install -y --no-install-recommends curl ca-certificates \
    && curl -fsSL -o /tmp/r-base-core.deb https://cloud.r-project.org/bin/linux/ubuntu/jammy-cran40/r-base-core_4.5.3-1.2204.0_amd64.deb \
    && echo '6f5326c445df9b19d81a626a3cff567ebf5c7b4253771e34a79ec3638a210e05  /tmp/r-base-core.deb' | sha256sum -c - \
    && apt-get install -y --no-install-recommends /tmp/r-base-core.deb \
    && rm -rf /var/lib/apt/lists/* /tmp/r-base-core.deb
