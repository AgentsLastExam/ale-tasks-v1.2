FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY assets/uv /usr/local/bin/uv
RUN uv pip install --system --python /usr/local/bin/python3 numpy==1.26.4 pandas==2.2.3
