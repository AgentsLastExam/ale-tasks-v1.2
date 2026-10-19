FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
COPY --from=uv /uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/flusight_offline_hosp_forecast_2024_12_14/base/input/
COPY --chown=user:user assets/software/ /home/user/flusight_offline_hosp_forecast_2024_12_14/base/software/
ENV PATH="/opt/cua-server/.venv/bin:/home/user/.local/bin:${PATH}"
RUN mkdir -p /home/user/flusight_offline_hosp_forecast_2024_12_14/base/output \
    /media/user/data/agenthle_stage1_tmp/uv-cache/precision_health_flusight_offline_hosp_forecast_2024_12_14_base \
    && chmod 0755 /home/user/flusight_offline_hosp_forecast_2024_12_14/base/software/*.sh \
    && uv python install 3.14.3 \
    && uv venv --python 3.14.3 /opt/cua-server/.venv \
    && uv pip install --python /opt/cua-server/.venv/bin/python numpy==2.4.4 pandas==3.0.2 \
    && chown -R user:user /home/user/flusight_offline_hosp_forecast_2024_12_14 /media/user/data/agenthle_stage1_tmp /opt/cua-server/.venv /home/user/.cache/uv /home/user/.local
