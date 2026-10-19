FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

RUN sed -i -e 's|http://archive.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20261009T000000Z/|g' \
           -e 's|http://security.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20261009T000000Z/|g' \
           /etc/apt/sources.list \
    && apt-get update -o Acquire::Check-Valid-Until=false \
    && apt-get install -y --no-install-recommends python-is-python3 \
    && rm -rf /var/lib/apt/lists/*
COPY assets/libgfortran.so.5 /usr/lib/x86_64-linux-gnu/libgfortran.so.5
COPY assets/uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/glm_lake_calibration/base/input/
COPY --chown=user:user assets/software/ /home/user/glm_lake_calibration/base/software/
ENV PATH="/opt/cua-server/.venv/bin:/home/user/.local/bin:${PATH}"
RUN chmod 0755 /home/user/glm_lake_calibration/base/software/glm \
       /home/user/glm_lake_calibration/base/software/run_glm_from_input.sh \
       /home/user/glm_lake_calibration/base/software/python_glm_env.sh \
       /home/user/glm_lake_calibration/base/software/bin/glm.bin \
    && mkdir -p /home/user/glm_lake_calibration/base/output \
    && chown -R user:user /home/user/glm_lake_calibration/base \
    && uv python install 3.14.3 \
    && uv venv --python 3.14.3 /opt/cua-server/.venv \
    && uv pip install --python /opt/cua-server/.venv/bin/python numpy==2.4.4 pandas==3.0.2 Pillow==12.2.0 \
    && chown -R user:user /opt/cua-server/.venv /home/user/.cache/uv /home/user/.local
