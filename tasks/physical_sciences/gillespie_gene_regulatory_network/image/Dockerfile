FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

# Keep this step identical across Tasks that use the same release, so Docker
# can reuse the layer without storing a separate uv binary in each asset set.
RUN set -eu; \
    curl -fLsS --retry 3 --connect-timeout 20 https://github.com/astral-sh/uv/releases/download/0.11.3/uv-x86_64-unknown-linux-gnu.tar.gz -o /tmp/uv-release.tar.gz; \
    echo "c0f3236f146e55472663cfbcc9be3042a9f1092275bbe3fe2a56a6cbfd3da5ce  /tmp/uv-release.tar.gz" | sha256sum -c -; \
    tar -xzOf /tmp/uv-release.tar.gz uv-x86_64-unknown-linux-gnu/uv > /usr/local/bin/uv; \
    echo "fa5fc652fa5ed5b44fa8e7dda507f27975c02f59643787fd8ab4bf36f1ba7438  /usr/local/bin/uv" | sha256sum -c -; \
    chmod 0755 /usr/local/bin/uv; \
    rm /tmp/uv-release.tar.gz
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
