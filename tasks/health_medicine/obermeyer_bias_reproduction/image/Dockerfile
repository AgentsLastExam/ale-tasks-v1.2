FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
COPY --from=uv /uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/obermeyer_bias_reproduction/base/input/
COPY --chown=user:user assets/software/ /home/user/obermeyer_bias_reproduction/base/software/
ENV PATH="/opt/cua-server/.venv/bin:/home/user/.local/bin:${PATH}"
RUN mkdir -p /home/user/obermeyer_bias_reproduction/base/output \
    /media/user/data/agenthle/health_medicine/obermeyer_bias_reproduction \
    && ln -s /home/user/obermeyer_bias_reproduction/base /media/user/data/agenthle/health_medicine/obermeyer_bias_reproduction/base \
    && chmod 0755 /home/user/obermeyer_bias_reproduction/base/software/python_with_task_deps.sh \
    && uv python install 3.11.15 3.14.3 \
    && uv venv --python 3.14.3 /opt/cua-server/.venv \
    && uv pip install --python /opt/cua-server/.venv/bin/python numpy==2.4.4 pandas==3.0.2 \
    && chown -R user:user /home/user/obermeyer_bias_reproduction /opt/cua-server/.venv /home/user/.local /home/user/.cache/uv
