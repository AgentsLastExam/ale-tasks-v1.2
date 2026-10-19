FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY assets/uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/gillespie_gene_regulatory_network/base/input/
ENV PATH="/home/user/.local/bin:${PATH}"
RUN chmod 0755 /usr/local/bin/uv \
    && ln -s /usr/bin/python3 /usr/bin/python \
    && mkdir -p /home/user/gillespie_gene_regulatory_network/base/output \
    && chown -R user:user /home/user/gillespie_gene_regulatory_network/base

USER user
# The recorded VM has uv-managed Python 3.11.15 on PATH. Keep ALE's python3 at 3.12.
RUN uv python install 3.11.15 \
    && UV_PYTHON_INSTALL_DIR=/tmp/gillespie-build-python UV_PROJECT_ENVIRONMENT=/tmp/gillespie-build-env \
    uv sync --frozen --project /home/user/gillespie_gene_regulatory_network/base/input/runtime_env \
    && rm -rf /tmp/gillespie-build-env
USER root
