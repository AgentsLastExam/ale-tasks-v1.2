FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY --from=uv /uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/ranking_node_feature_parity_recovery_instance_1/base/input/
ENV PATH="/opt/cua-server/.venv/bin:/home/user/.local/bin:${PATH}"
RUN mkdir -p /home/user/ranking_node_feature_parity_recovery_instance_1/base/output \
    && uv python install 3.14.3 \
    && uv venv --python 3.14.3 /opt/cua-server/.venv \
    && uv pip install --python /opt/cua-server/.venv/bin/python numpy==2.4.4 pandas==3.0.2 Pillow==12.2.0 \
    && chown -R user:user /home/user/ranking_node_feature_parity_recovery_instance_1 /opt/cua-server/.venv /home/user/.cache/uv /home/user/.local

# Warm the lockfile cache without materializing the per-run workspace.
USER user
RUN UV_PROJECT_ENVIRONMENT=/tmp/ranking-build-env \
    uv sync --project /home/user/ranking_node_feature_parity_recovery_instance_1/base/input/runtime_env --frozen \
    && rm -rf /tmp/ranking-build-env
USER root
