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
COPY --chown=user:user assets/input/ /home/user/data_pipeline_etl_instance_1/base/input/
COPY --chown=user:user assets/software/ /home/user/data_pipeline_etl_instance_1/base/software/
ENV PATH="/opt/cua-server/.venv/bin:/home/user/.local/bin:${PATH}"

# Match the historical VM's system Python as well as the staged uv environment.
RUN chmod 0755 /usr/local/bin/uv /home/user/data_pipeline_etl_instance_1/base/software/python_etl_env.sh \
    && mkdir -p /home/user/data_pipeline_etl_instance_1/base/output \
    && chown -R user:user /home/user/data_pipeline_etl_instance_1/base \
    && uv python install 3.14.3 \
    && uv venv --python 3.14.3 /opt/cua-server/.venv \
    && uv pip install --python /opt/cua-server/.venv/bin/python numpy==2.4.4 pandas==3.0.2 Pillow==12.2.0 \
    && chown -R user:user /opt/cua-server/.venv /home/user/.cache/uv /home/user/.local

USER user
RUN uv python install 3.11.15 \
    && UV_CACHE_DIR=/home/user/data_pipeline_etl_instance_1/base/output/_runtime/.uv-cache \
    UV_PYTHON_INSTALL_DIR=/tmp/etl-build-python UV_PROJECT_ENVIRONMENT=/tmp/etl-build-env \
    uv sync --frozen --project /home/user/data_pipeline_etl_instance_1/base/input/runtime_env \
    && rm -rf /tmp/etl-build-env
USER root
