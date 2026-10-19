FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
COPY --from=uv /uv /usr/local/bin/uv
RUN uv pip install --system --python /usr/local/bin/python3 numpy==2.4.4 Pillow==12.2.0
