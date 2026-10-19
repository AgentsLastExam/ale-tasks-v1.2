FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY --from=uv /uv /usr/local/bin/uv
COPY install-qe-bgw.sh /tmp/install-qe-bgw.sh
COPY --chown=user:user assets/input/ /home/user/computational_materials_science/base/input/
COPY --chown=user:user assets/software/ /home/user/computational_materials_science/base/software/
ENV PATH="/opt/cua-server/.venv/bin:/home/user/.local/bin:${PATH}"
RUN --mount=type=bind,source=assets/qe-bgw-6.7.0-4.0-linux-x86_64.tar.zst,target=/tmp/qe-bgw.tar.zst,readonly \
    apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends openssh-client zstd \
    && QE_BGW_ARCHIVE=/tmp/qe-bgw.tar.zst bash /tmp/install-qe-bgw.sh \
    && rm /tmp/install-qe-bgw.sh \
    && mkdir -p /home/user/computational_materials_science/base/output \
       /media/user/data/agenthle/physical_sciences/computational_materials_science \
    && chmod +x /home/user/computational_materials_science/base/software/*.sh \
    && ln -s /home/user/computational_materials_science/base /media/user/data/agenthle/physical_sciences/computational_materials_science/base \
    && uv python install 3.14.3 3.11.15 \
    && uv venv --python 3.14.3 /opt/cua-server/.venv \
    && uv pip install --python /opt/cua-server/.venv/bin/python numpy==2.4.4 pandas==3.0.2 Pillow==12.2.0 \
    && chown -R user:user /home/user/computational_materials_science /opt/cua-server/.venv /home/user/.cache/uv /home/user/.local
