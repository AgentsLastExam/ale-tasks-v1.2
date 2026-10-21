FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
ENV DEBIAN_FRONTEND=noninteractive
RUN sed -i -e 's|http://archive.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20260918T000000Z/|g' \
           -e 's|http://security.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20260918T000000Z/|g' \
           /etc/apt/sources.list \
    && apt-get update -o Acquire::Check-Valid-Until=false \
    && curl -fsSL -o /tmp/r-4.3.2.deb https://cdn.rstudio.com/r/ubuntu-2204/pkgs/r-4.3.2_1_amd64.deb \
    && echo '8c29c61534106f2b9f46f94e31c817bed5921d5c4418d5961ca4129e466ccbde  /tmp/r-4.3.2.deb' | sha256sum -c - \
    && apt-get install -y --no-install-recommends /tmp/r-4.3.2.deb build-essential gfortran pkg-config zlib1g-dev libcurl4-openssl-dev libssl-dev libxml2-dev \
    && rm -rf /var/lib/apt/lists/* /tmp/r-4.3.2.deb
COPY r-packages.lock.json install-r-packages.py /tmp/
RUN --mount=type=bind,source=assets/r-src,target=/tmp/r-src,readonly \
    python3 /tmp/install-r-packages.py /tmp/r-packages.lock.json /tmp/r-src 0 15
RUN --mount=type=bind,source=assets/r-src,target=/tmp/r-src,readonly \
    python3 /tmp/install-r-packages.py /tmp/r-packages.lock.json /tmp/r-src 15 30
RUN --mount=type=bind,source=assets/r-src,target=/tmp/r-src,readonly \
    python3 /tmp/install-r-packages.py /tmp/r-packages.lock.json /tmp/r-src 30 41 \
    && rm /tmp/r-packages.lock.json /tmp/install-r-packages.py
RUN --mount=type=bind,source=assets/input/LTMLE_Targeted_Bootstrap_Task_INPUT/lmtp-bootstrap,target=/tmp/lmtp-src,readonly \
    /opt/R/4.3.2/bin/R CMD INSTALL --no-multiarch --library=/opt/R/4.3.2/lib/R/library /tmp/lmtp-src
RUN --mount=type=bind,source=check-runtime.py,target=/tmp/check-runtime.py,readonly \
    --mount=type=bind,source=assets/input/public_benchmark/runtime_manifest.json,target=/tmp/runtime_manifest.json,readonly \
    python3 /tmp/check-runtime.py /tmp/runtime_manifest.json
COPY --chown=user:user assets/input/ /home/user/ltmle_targeted_bootstrap_simulation_study/base/input/
RUN mkdir -p /home/user/ltmle_targeted_bootstrap_simulation_study/base/output \
      /media/user/data/agenthle/health_medicine/ltmle_targeted_bootstrap_simulation_study \
    && ln -s /home/user/ltmle_targeted_bootstrap_simulation_study/base \
      /media/user/data/agenthle/health_medicine/ltmle_targeted_bootstrap_simulation_study/base \
    && chown -R user:user /home/user/ltmle_targeted_bootstrap_simulation_study
