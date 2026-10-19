FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY --from=uv /uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/phonon_dispersion_thermodynamics/base/input/
COPY --chown=user:user assets/software/ /home/user/phonon_dispersion_thermodynamics/base/software/
ENV PATH="/opt/cua-server/.venv/bin:/home/user/.local/bin:${PATH}"
RUN mkdir -p /home/user/phonon_dispersion_thermodynamics/base/output \
    /media/user/data/agenthle/physical_sciences/phonon_dispersion_thermodynamics \
    && ln -s /home/user/phonon_dispersion_thermodynamics/base /media/user/data/agenthle/physical_sciences/phonon_dispersion_thermodynamics/base \
    && uv python install 3.14.3 3.11.15 \
    && uv venv --python 3.14.3 /opt/cua-server/.venv \
    && uv pip install --python /opt/cua-server/.venv/bin/python numpy==2.4.4 pandas==3.0.2 Pillow==12.2.0 \
    && chown -R user:user /home/user/phonon_dispersion_thermodynamics /opt/cua-server/.venv /home/user/.cache/uv /home/user/.local

# The optional task runtime is resolved and created by the agent, as on the VM.
