FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
COPY --from=uv /uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/cell_tracking_instance_1/base/input/
COPY --chown=user:user assets/software/ /home/user/cell_tracking_instance_1/base/software/
ENV PATH="/opt/cua-server/.venv/bin:/home/user/.local/bin:${PATH}"
RUN mkdir -p /home/user/cell_tracking_instance_1/base/output /media/user/data/agenthle/life_sciences/cell_tracking_instance_1 \
    && ln -s /home/user/cell_tracking_instance_1/base /media/user/data/agenthle/life_sciences/cell_tracking_instance_1/base \
    && chmod 0755 /home/user/cell_tracking_instance_1/base/software/python_cell_tracking.sh \
    && uv python install 3.14.3 \
    && uv venv --python 3.14.3 /opt/cua-server/.venv \
    && uv pip install --python /opt/cua-server/.venv/bin/python numpy==2.4.4 pandas==3.0.2 Pillow==12.2.0 \
    && chown -R user:user /home/user/cell_tracking_instance_1 /opt/cua-server/.venv /home/user/.cache/uv /home/user/.local
