FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

# The archived agent used the VM's Node installation for output validation.
# The verified release's node binary is byte-identical to the original VM's.
RUN curl -fsSL https://nodejs.org/dist/v24.12.0/node-v24.12.0-linux-x64.tar.xz -o /tmp/node.tar.xz \
    && echo 'bdebee276e58d0ef5448f3d5ac12c67daa963dd5e0a9bb621a53d1cefbc852fd  /tmp/node.tar.xz' | sha256sum -c - \
    && tar -xJf /tmp/node.tar.xz -C /tmp node-v24.12.0-linux-x64/bin/node \
    && install -m 0755 /tmp/node-v24.12.0-linux-x64/bin/node /usr/local/bin/node \
    && ln -s /usr/bin/python3.10 /usr/local/bin/python \
    && rm -rf /tmp/node.tar.xz /tmp/node-v24.12.0-linux-x64
COPY --from=uv /uv /usr/local/bin/uv

COPY --chown=user:user assets/input/ /home/user/k8s_payment_api_root_cause_analysis/base/input/
COPY --chown=user:user assets/software/ /home/user/k8s_payment_api_root_cause_analysis/base/software/
RUN mkdir -p /home/user/k8s_payment_api_root_cause_analysis/base/output \
    && chown -R user:user /home/user/k8s_payment_api_root_cause_analysis/base
