FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

RUN sed -i -e 's|http://archive.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20251001T000000Z/|g' \
           -e 's|http://security.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20251001T000000Z/|g' \
           /etc/apt/sources.list \
    && apt-get update -o Acquire::Check-Valid-Until=false \
    && apt-get install -y --no-install-recommends jq=1.6-2.1ubuntu3.1 \
    && rm -rf /var/lib/apt/lists/* \
    && ln -s /usr/bin/python3.10 /usr/bin/python \
    && ln -s /usr/bin/python3.10 /usr/local/bin/python

COPY --chown=user:user assets/input/ /home/user/internal_employee_agent_instance_1/base/input/
COPY --chown=user:user assets/software/ /home/user/internal_employee_agent_instance_1/base/software/
RUN mkdir -p /home/user/internal_employee_agent_instance_1/base/output \
    && chown -R user:user /home/user/internal_employee_agent_instance_1/base
