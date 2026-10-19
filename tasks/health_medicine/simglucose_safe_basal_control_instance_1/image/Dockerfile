FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY --from=uv /uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/simglucose_safe_basal_control_instance_1/base/input/
COPY --chown=user:user assets/software/ /home/user/simglucose_safe_basal_control_instance_1/base/software/
ENV PATH="/opt/cua-server/.venv/bin:/home/user/.local/bin:${PATH}"
RUN uv python install 3.14.3 3.11.15 \
    && uv venv --python 3.14.3 /opt/cua-server/.venv \
    && uv pip install --python /opt/cua-server/.venv/bin/python numpy==2.4.4 pandas==3.0.2 \
    && mkdir -p /home/user/simglucose_safe_basal_control_instance_1/base/output \
      /media/user/data/agenthle/health_medicine/simglucose_safe_basal_control_instance_1 \
    && ln -s /home/user/simglucose_safe_basal_control_instance_1/base \
      /media/user/data/agenthle/health_medicine/simglucose_safe_basal_control_instance_1/base \
    && chown -R user:user /home/user/simglucose_safe_basal_control_instance_1 \
      /opt/cua-server/.venv /home/user/.cache/uv /home/user/.local
