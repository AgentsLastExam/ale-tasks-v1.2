FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY assets/uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/zdock_hiv_dimer_interface_scoring_v1/base/input/
ENV PATH="/opt/cua-server/.venv/bin:/home/user/.local/bin:${PATH}"
RUN mkdir -p /home/user/zdock_hiv_dimer_interface_scoring_v1/base/output \
    && chown -R user:user /home/user/zdock_hiv_dimer_interface_scoring_v1/base \
    && uv python install 3.14.3 \
    && uv venv --python 3.14.3 /opt/cua-server/.venv \
    && uv pip install --python /opt/cua-server/.venv/bin/python numpy==2.4.4 pandas==3.0.2 Pillow==12.2.0 \
    && chown -R user:user /opt/cua-server/.venv /home/user/.cache/uv /home/user/.local
