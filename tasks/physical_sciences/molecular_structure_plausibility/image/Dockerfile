FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY assets/uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/molecular_structure_plausibility/base/input/
COPY --chown=user:user assets/software/ /home/user/molecular_structure_plausibility/base/software/
ENV PATH="/home/user/.local/bin:${PATH}"
RUN chmod 0755 /usr/local/bin/uv \
    && ln -s /usr/bin/python3.10 /usr/bin/python \
    && mkdir -p /home/user/molecular_structure_plausibility/base/output \
    && chown -R user:user /home/user/molecular_structure_plausibility/base

# v1.1's uv selects this installed Python for the task's frozen runtime.
USER user
RUN uv python install 3.11.15 \
    && UV_PYTHON_INSTALL_DIR=/tmp/molecular-build-python UV_PROJECT_ENVIRONMENT=/tmp/molecular-build-env \
    uv sync --frozen --project /home/user/molecular_structure_plausibility/base/input/runtime_env \
    && rm -rf /tmp/molecular-build-env
USER root
