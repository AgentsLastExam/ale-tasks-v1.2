FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY assets/uv /usr/local/bin/uv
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
