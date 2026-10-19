FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

# The archived agent inspected the problem with pdftotext; pin its VM version.
RUN sed -i -e 's|http://archive.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20261009T000000Z/|g' \
           -e 's|http://security.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20261009T000000Z/|g' \
           /etc/apt/sources.list \
    && apt-get update -o Acquire::Check-Valid-Until=false \
    && apt-get install -y --no-install-recommends poppler-utils=22.02.0-2ubuntu0.14 build-essential unzip \
    && rm -rf /var/lib/apt/lists/*
COPY --chown=user:user assets/input/ /home/user/cp_test_gen_1/default/input/
RUN mkdir -p /home/user/cp_test_gen_1/default/output \
    && chown -R user:user /home/user/cp_test_gen_1/default
