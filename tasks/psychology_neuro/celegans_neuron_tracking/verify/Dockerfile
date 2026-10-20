FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_PYTHON=3.11.15 UV_PYTHON_INSTALL_DIR=/opt/ale-uv-python
RUN uv python install 3.11.15 --no-bin
