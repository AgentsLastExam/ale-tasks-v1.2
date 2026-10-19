FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY --from=uv /uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/climate_prediction/base/input/
COPY --chown=user:user assets/software/ /home/user/climate_prediction/base/software/
ENV PATH="/opt/cua-server/.venv/bin:/home/user/.local/bin:${PATH}"
RUN mkdir -p /home/user/climate_prediction/base/output \
    /media/user/data/agenthle/physical_sciences/climate_prediction \
    && chmod +x /home/user/climate_prediction/base/software/*.sh \
    && ln -s /home/user/climate_prediction/base /media/user/data/agenthle/physical_sciences/climate_prediction/base \
    && uv python install 3.14.3 3.11.15 \
    && uv venv --python 3.14.3 /opt/cua-server/.venv \
    && uv pip install --python /opt/cua-server/.venv/bin/python numpy==2.4.4 pandas==3.0.2 Pillow==12.2.0 \
    && chown -R user:user /home/user/climate_prediction /opt/cua-server/.venv /home/user/.cache/uv /home/user/.local

# The original wrapper creates the locked task environment under output at runtime.
