FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

# The VM trajectory uses its system Python and ripgrep to inspect staged sources.
RUN sed -i -e 's|http://archive.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20260501T000000Z/|g' \
           -e 's|http://security.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20260501T000000Z/|g' \
           /etc/apt/sources.list \
    && apt-get update -o Acquire::Check-Valid-Until=false \
    && apt-get install -y --no-install-recommends ripgrep=13.0.0-2ubuntu0.1 \
    && rm -rf /var/lib/apt/lists/* \
    && ln -s /usr/bin/python3.10 /usr/local/bin/python

COPY --chown=user:user assets/input/ /home/user/sse_northbound_programmatic_trading_01/base/input/
COPY --chown=user:user assets/software/ /home/user/sse_northbound_programmatic_trading_01/base/software/
RUN mkdir -p /home/user/sse_northbound_programmatic_trading_01/base/output \
    && chown -R user:user /home/user/sse_northbound_programmatic_trading_01/base
