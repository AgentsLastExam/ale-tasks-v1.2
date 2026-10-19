FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY --from=uv /uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/mpc_control_building_v1/base/input/
COPY --chown=user:user assets/software/ /home/user/mpc_control_building_v1/base/software/
ENV PATH="/opt/cua-server/.venv/bin:/home/user/.local/bin:${PATH}"
RUN --mount=type=bind,source=assets/energyplus-22.1.0.tar.gz,target=/tmp/energyplus.tar.gz,readonly \
    echo 'b8f0a446e1fb55791e113981a3524d70bf4046a49c8ae3b68c193677fd773a8b  /tmp/energyplus.tar.gz' | sha256sum -c - \
    && mkdir -p /opt/energyplus-22.1.0 /home/user/mpc_control_building_v1/base/output \
    /media/user/data/agenthle/engineering/mpc_control_building_v1 \
    && tar -xzf /tmp/energyplus.tar.gz -C /opt/energyplus-22.1.0 --strip-components=1 \
    && /opt/energyplus-22.1.0/energyplus --version | grep '22.1.0-ed759b17ee' \
    && find /home/user/mpc_control_building_v1/base/software -type f -exec chmod +x '{}' + \
    && ln -s /home/user/mpc_control_building_v1/base /media/user/data/agenthle/engineering/mpc_control_building_v1/base \
    && uv python install 3.14.3 3.11.15 \
    && uv venv --python 3.14.3 /opt/cua-server/.venv \
    && uv pip install --python /opt/cua-server/.venv/bin/python numpy==2.4.4 pandas==3.0.2 Pillow==12.2.0 \
    && chown -R user:user /home/user/mpc_control_building_v1 /opt/cua-server/.venv /home/user/.cache/uv /home/user/.local
