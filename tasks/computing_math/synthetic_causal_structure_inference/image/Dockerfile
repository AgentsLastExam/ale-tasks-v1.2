FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY assets/uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/synthetic_causal_structure_inference/base/input/
COPY --chown=user:user assets/software/ /home/user/synthetic_causal_structure_inference/base/software/
ENV PATH="/home/user/.local/bin:${PATH}"
RUN chmod 0755 /usr/local/bin/uv /home/user/synthetic_causal_structure_inference/base/software/python_causal_env.sh \
    && mkdir -p /home/user/synthetic_causal_structure_inference/base/output \
    && chown -R user:user /home/user/synthetic_causal_structure_inference/base

# The v1.1 agent's wrapper selected CPython 3.11.15 and the staged uv lock.
USER user
RUN uv python install 3.11.15 \
    && UV_PYTHON_INSTALL_DIR=/tmp/causal-build-python UV_PROJECT_ENVIRONMENT=/tmp/causal-build-env \
    uv sync --frozen --project /home/user/synthetic_causal_structure_inference/base/input/runtime_env \
    && rm -rf /tmp/causal-build-env
USER root
