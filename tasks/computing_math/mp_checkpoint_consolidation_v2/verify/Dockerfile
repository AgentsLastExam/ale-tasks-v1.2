FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
COPY --from=uv /uv /usr/local/bin/uv
RUN uv pip install --no-cache --system --python /usr/local/bin/python3 --index-url https://download.pytorch.org/whl/cpu torch==2.11.0+cpu \
    && uv pip install --no-cache --system --python /usr/local/bin/python3 safetensors==0.7.0 numpy==2.2.6 packaging==25.0
