FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY assets/uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/causal_ihdp_ite_estimation_6a_v1/base/input/
COPY --chown=user:user assets/software/ /home/user/causal_ihdp_ite_estimation_6a_v1/base/software/
ENV PATH="/opt/cua-server/.venv/bin:/home/user/.local/bin:${PATH}"
RUN mkdir -p /home/user/causal_ihdp_ite_estimation_6a_v1/base/output \
    && chown -R user:user /home/user/causal_ihdp_ite_estimation_6a_v1/base \
    && chmod 0755 /home/user/causal_ihdp_ite_estimation_6a_v1/base/software/python_with_task_deps.sh \
    && uv python install 3.14.3 \
    && uv venv --python 3.14.3 /opt/cua-server/.venv \
    && uv pip install --python /opt/cua-server/.venv/bin/python numpy==2.4.4 pandas==3.0.2 Pillow==12.2.0 \
    && chown -R user:user /opt/cua-server/.venv /home/user/.cache/uv /home/user/.local
