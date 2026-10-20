FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
RUN --mount=type=bind,source=assets/python312-vm.tar.gz,target=/tmp/python312-vm.tar.gz,readonly \
    echo '0e4951a877a3a94a76f641c8b2541481c40e3d6bbe4e1a97ebc568481c4cfdd3  /tmp/python312-vm.tar.gz' | sha256sum -c - \
    && mkdir /tmp/v11-python312 \
    && tar -xzf /tmp/python312-vm.tar.gz -C /tmp/v11-python312 \
    && install -m 0755 /tmp/v11-python312/python3.12-vm /usr/bin/python3.12 \
    && mkdir -p /usr/lib/python3.12 \
    && cp -a /tmp/v11-python312/python3.12-stdlib/. /usr/lib/python3.12/ \
    && find /usr/lib/python3.12 -type f -exec chmod go-w {} + \
    && rm -rf /tmp/v11-python312
