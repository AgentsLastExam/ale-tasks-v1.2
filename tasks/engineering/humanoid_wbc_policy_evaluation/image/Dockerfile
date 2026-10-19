FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY --from=uv /uv /usr/local/bin/uv
RUN apt-get update && apt-get install -y --no-install-recommends \
      ffmpeg libosmesa6 \
    && rm -rf /var/lib/apt/lists/*
ENV UV_PYTHON_INSTALL_DIR=/opt/ale-uv-python
RUN uv python install 3.11.15 --no-bin \
    && chown -R user:user /home/user/.cache/uv
COPY --chown=user:user assets/input/ /home/user/humanoid_wbc_policy_evaluation/base/input/
RUN mkdir -p /home/user/humanoid_wbc_policy_evaluation/base/output \
    && chown -R user:user /home/user/humanoid_wbc_policy_evaluation
