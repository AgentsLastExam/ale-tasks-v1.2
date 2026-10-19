FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY assets/uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/agora_governance_classify_instance_1/base/input/
COPY --chown=user:user assets/software/ /home/user/agora_governance_classify_instance_1/base/software/
ENV PATH="/opt/cua-server/.venv/bin:${PATH}"
RUN chmod 0755 /usr/local/bin/uv /home/user/agora_governance_classify_instance_1/base/software/python \
    && mkdir -p /home/user/agora_governance_classify_instance_1/base/output \
    && chown -R user:user /home/user/agora_governance_classify_instance_1/base \
    && uv python install 3.14.3 \
    && uv venv --python 3.14.3 /opt/cua-server/.venv \
    && uv pip install --python /opt/cua-server/.venv/bin/python numpy==2.4.4 pandas==3.0.2 Pillow==12.2.0 \
    && chown -R user:user /opt/cua-server/.venv /home/user/.cache/uv /home/user/.local
