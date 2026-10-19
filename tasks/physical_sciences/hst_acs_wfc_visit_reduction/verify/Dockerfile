FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY --from=uv /uv /usr/local/bin/uv
COPY --chown=user:user assets/runtime_env/ /tmp/hst-runtime/
ENV PATH="/opt/cua-server/.venv/bin:/home/user/.local/bin:${PATH}"
RUN uv python install 3.14.3 3.11.15 \
    && uv venv --python 3.14.3 /opt/cua-server/.venv \
    && uv pip install --python /opt/cua-server/.venv/bin/python numpy==2.4.4 \
    && chown -R user:user /opt/cua-server/.venv /home/user/.cache/uv /home/user/.local \
    && printf 'user ALL=(ALL) NOPASSWD: ALL\n' > /etc/sudoers.d/ale-hst-replay \
    && chmod 0440 /etc/sudoers.d/ale-hst-replay \
    && sudo -n -H -u user -- env UV_PROJECT_ENVIRONMENT=/tmp/hst-deps uv venv --python 3.11.15 /tmp/hst-deps \
    && sudo -n -H -u user -- env UV_PROJECT_ENVIRONMENT=/tmp/hst-deps uv sync --frozen --project /tmp/hst-runtime --no-install-project \
    && rm -rf /tmp/hst-deps /tmp/hst-runtime
