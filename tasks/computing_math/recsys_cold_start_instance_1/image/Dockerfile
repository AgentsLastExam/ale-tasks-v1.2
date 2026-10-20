FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
RUN set -eu; \
    curl -fLsS --retry 3 --connect-timeout 20 https://github.com/astral-sh/uv/releases/download/0.11.3/uv-x86_64-unknown-linux-gnu.tar.gz -o /tmp/uv-release.tar.gz; \
    echo "c0f3236f146e55472663cfbcc9be3042a9f1092275bbe3fe2a56a6cbfd3da5ce  /tmp/uv-release.tar.gz" | sha256sum -c -; \
    tar -xzOf /tmp/uv-release.tar.gz uv-x86_64-unknown-linux-gnu/uv > /usr/local/bin/uv; \
    echo "fa5fc652fa5ed5b44fa8e7dda507f27975c02f59643787fd8ab4bf36f1ba7438  /usr/local/bin/uv" | sha256sum -c -; \
    chmod 0755 /usr/local/bin/uv; \
    rm /tmp/uv-release.tar.gz

COPY --chown=user:user assets/input/ /home/user/recsys_cold_start_instance_1/base/input/
COPY --chown=user:user assets/software/ /home/user/recsys_cold_start_instance_1/base/software/
RUN chmod 0755 /usr/local/bin/uv /home/user/recsys_cold_start_instance_1/base/software/*.sh \
    && mkdir -p /home/user/recsys_cold_start_instance_1/base/output \
    && chown -R user:user /home/user/recsys_cold_start_instance_1/base

# Warm the uv cache with the VM's Python 3.10 and the original lock, without
# pre-materializing the environment the task asks the agent to create.
USER user
RUN UV_PROJECT_ENVIRONMENT=/tmp/recsys-build-env \
    uv sync --frozen --project /home/user/recsys_cold_start_instance_1/base/input/runtime_env \
    && rm -rf /tmp/recsys-build-env
USER root
