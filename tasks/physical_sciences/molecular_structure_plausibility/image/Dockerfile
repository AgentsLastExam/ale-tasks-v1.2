FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

RUN set -eu; \
    curl -fLsS --retry 3 --connect-timeout 20 https://github.com/astral-sh/uv/releases/download/0.11.3/uv-x86_64-unknown-linux-gnu.tar.gz -o /tmp/uv-release.tar.gz; \
    echo "c0f3236f146e55472663cfbcc9be3042a9f1092275bbe3fe2a56a6cbfd3da5ce  /tmp/uv-release.tar.gz" | sha256sum -c -; \
    tar -xzOf /tmp/uv-release.tar.gz uv-x86_64-unknown-linux-gnu/uv > /usr/local/bin/uv; \
    echo "fa5fc652fa5ed5b44fa8e7dda507f27975c02f59643787fd8ab4bf36f1ba7438  /usr/local/bin/uv" | sha256sum -c -; \
    chmod 0755 /usr/local/bin/uv; \
    rm /tmp/uv-release.tar.gz
COPY --chown=user:user assets/input/ /home/user/molecular_structure_plausibility/base/input/
COPY --chown=user:user assets/software/ /home/user/molecular_structure_plausibility/base/software/
ENV PATH="/home/user/.local/bin:${PATH}"
RUN chmod 0755 /usr/local/bin/uv \
    && ln -s /usr/bin/python3.10 /usr/bin/python \
    && mkdir -p /home/user/molecular_structure_plausibility/base/output \
    && chown -R user:user /home/user/molecular_structure_plausibility/base

# v1.1's uv selects this installed Python for the task's frozen runtime.
USER user
RUN uv python install 3.11.15 \
    && UV_PYTHON_INSTALL_DIR=/tmp/molecular-build-python UV_PROJECT_ENVIRONMENT=/tmp/molecular-build-env \
    uv sync --frozen --project /home/user/molecular_structure_plausibility/base/input/runtime_env \
    && rm -rf /tmp/molecular-build-env
USER root
