FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY --from=uv /uv /usr/local/bin/uv
ENV PATH="/opt/cua-server/.venv/bin:/home/user/.local/bin:${PATH}"
RUN apt-get update \
    && apt-get install -y --no-install-recommends python3.10-dev \
    && rm -rf /var/lib/apt/lists/* \
    && uv python install 3.14.3 \
    && uv venv --python 3.14.3 /opt/cua-server/.venv \
    && uv pip install --python /opt/cua-server/.venv/bin/python numpy==2.4.4 pandas==3.0.2 \
    && mkdir -p /home/user/nsclc_radiomics_cox_signature_v1/base/output \
      /media/user/data/agenthle/health_medicine/nsclc_radiomics_cox_signature_v1 \
    && ln -s /home/user/nsclc_radiomics_cox_signature_v1/base \
      /media/user/data/agenthle/health_medicine/nsclc_radiomics_cox_signature_v1/base \
    && chown -R user:user /home/user/nsclc_radiomics_cox_signature_v1 \
      /opt/cua-server/.venv /home/user/.cache/uv /home/user/.local
COPY --chown=user:user assets/input/ /home/user/nsclc_radiomics_cox_signature_v1/base/input/
