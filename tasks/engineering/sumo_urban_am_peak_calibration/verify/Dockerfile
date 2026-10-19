FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
COPY --from=uv /uv /usr/local/bin/uv
COPY assets/runtime_env/ /tmp/runtime_env/
# Install the task's locked SUMO 1.26.0, lxml and jsonschema under the same
# Python minor version as the original protected evaluator runtime.
RUN UV_LINK_MODE=copy uv sync --frozen --project /tmp/runtime_env --python /usr/bin/python3.10 \
    && rm /tmp/runtime_env/.venv/bin/python \
    && cp /usr/bin/python3.10 /tmp/runtime_env/.venv/bin/python
