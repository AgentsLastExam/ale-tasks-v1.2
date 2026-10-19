FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY assets/uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/clustered_cyclic_code_circuit_level_simulation/base/input/
COPY --chown=user:user assets/software/ /home/user/clustered_cyclic_code_circuit_level_simulation/base/software/
RUN chmod 0755 /usr/local/bin/uv \
    && ln -s /usr/local/bin/python3 /usr/bin/python3.12 \
    && mkdir -p /home/user/clustered_cyclic_code_circuit_level_simulation/base/output \
    && chown -R user:user /home/user/clustered_cyclic_code_circuit_level_simulation/base

# Keep the task's locked simulator separate from the verifier interpreter.
USER user
RUN UV_PROJECT_ENVIRONMENT=/tmp/qec-build-env \
    uv sync --locked --project /home/user/clustered_cyclic_code_circuit_level_simulation/base/input/runtime_env \
    && rm -rf /tmp/qec-build-env
USER root
