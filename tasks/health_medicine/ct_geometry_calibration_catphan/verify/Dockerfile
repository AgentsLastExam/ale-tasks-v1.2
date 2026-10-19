FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
COPY --from=uv /uv /usr/local/bin/uv
RUN uv pip install --no-cache --system --python /usr/local/bin/python3 numpy==2.2.6 scipy==1.15.3 scikit-image==0.25.2
