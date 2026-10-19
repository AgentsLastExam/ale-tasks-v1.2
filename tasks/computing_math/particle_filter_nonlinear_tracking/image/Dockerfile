FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY --from=uv /uv /usr/local/bin/uv

# The original task wrapper creates its own Python 3.10 environment in output.
# Populate the unprivileged user's uv cache at build time, while leaving output empty.
COPY --chown=user:user assets/input/ /home/user/particle_filter_nonlinear_tracking/base/input/
COPY --chown=user:user assets/software/ /home/user/particle_filter_nonlinear_tracking/base/software/
RUN mkdir -p /home/user/particle_filter_nonlinear_tracking/base/output \
    && chown -R user:user /home/user/particle_filter_nonlinear_tracking/base \
    && chmod 0755 /home/user/particle_filter_nonlinear_tracking/base/software/python.sh \
    && python3 -m pip install --no-cache-dir numpy==1.26.4

USER user
RUN UV_PROJECT_ENVIRONMENT=/tmp/particle-filter-env \
    uv sync --python /usr/bin/python3.10 --project /home/user/particle_filter_nonlinear_tracking/base/input/runtime_env --frozen \
    && rm -rf /tmp/particle-filter-env
USER root
