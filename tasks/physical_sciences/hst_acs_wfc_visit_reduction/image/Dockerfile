FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY --from=uv /uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/hst_acs_wfc_visit_reduction/base/input/
COPY --chown=user:user assets/software/ /home/user/hst_acs_wfc_visit_reduction/base/software/
ENV PATH="/opt/cua-server/.venv/bin:/home/user/.local/bin:${PATH}"
RUN mkdir -p /home/user/hst_acs_wfc_visit_reduction/base/output \
    /media/user/data/agenthle/physical_sciences/hst_acs_wfc_visit_reduction \
    && find /home/user/hst_acs_wfc_visit_reduction/base/software -type f -exec chmod +x '{}' + \
    && ln -s /home/user/hst_acs_wfc_visit_reduction/base /media/user/data/agenthle/physical_sciences/hst_acs_wfc_visit_reduction/base \
    && uv python install 3.14.3 3.11.15 \
    && uv venv --python 3.14.3 /opt/cua-server/.venv \
    && uv pip install --python /opt/cua-server/.venv/bin/python numpy==2.4.4 pandas==3.0.2 Pillow==12.2.0 \
    && chown -R user:user /home/user/hst_acs_wfc_visit_reduction /opt/cua-server/.venv /home/user/.cache/uv /home/user/.local
