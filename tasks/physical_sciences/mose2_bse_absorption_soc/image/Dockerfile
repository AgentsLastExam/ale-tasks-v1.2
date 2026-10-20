FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0 AS vm-python310
COPY vm-python310-sources.json install-vm-python310.py /tmp/
RUN python3 /tmp/install-vm-python310.py /tmp/vm-python310-sources.json /tmp/vm-python310

FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
COPY --from=uv /uv /usr/local/bin/uv
COPY install-qe-bgw.sh /tmp/install-qe-bgw.sh
RUN apt-get update \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends openssh-client zstd \
    && bash /tmp/install-qe-bgw.sh \
    && rm /tmp/install-qe-bgw.sh
RUN DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends libimagequant0 libraqm0
COPY --from=vm-python310 --chown=user:user /tmp/vm-python310/ /home/user/.local/lib/python3.10/site-packages/
COPY --chown=user:user assets/input/ /home/user/mose2_bse_absorption_soc/base/input/
COPY --chown=user:user assets/software/ /home/user/mose2_bse_absorption_soc/base/software/
ENV PATH="/opt/cua-server/.venv/bin:/home/user/.local/bin:${PATH}"
RUN mkdir -p /home/user/mose2_bse_absorption_soc/base/output /media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc \
    && ln -s /home/user/mose2_bse_absorption_soc/base /media/user/data/agenthle/physical_sciences/mose2_bse_absorption_soc/base \
    && chown -R user:user /home/user/mose2_bse_absorption_soc \
    && su -s /bin/bash user -c 'TASK_ROOT=/home/user/mose2_bse_absorption_soc/base bash /home/user/mose2_bse_absorption_soc/base/software/install_software.sh' \
    && uv python install 3.14.3 3.11.15 \
    && uv venv --python 3.14.3 /opt/cua-server/.venv \
    && uv pip install --python /opt/cua-server/.venv/bin/python numpy==2.4.4 pandas==3.0.2 Pillow==12.2.0 \
    && chown -R user:user /home/user/mose2_bse_absorption_soc /opt/cua-server/.venv /home/user/.cache/uv /home/user/.local
