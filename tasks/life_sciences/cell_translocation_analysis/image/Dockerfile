FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
RUN sed -i -e 's|http://archive.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20261009T000000Z/|g' \
           -e 's|http://security.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20261009T000000Z/|g' /etc/apt/sources.list \
    && apt-get update -o Acquire::Check-Valid-Until=false \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
       python-is-python3 openjdk-11-jre-headless libgtk-3-0 libgl1 libgomp1 \
       libnotify4 libsm6 libxtst6 libjpeg-turbo8 libopenjp2-7 libtiff5 libxcb1 \
    && rm -rf /var/lib/apt/lists/*
COPY assets/uv /usr/local/bin/uv
COPY assets/cellprofiler/ /opt/cellprofiler-4.2.8/
COPY --chown=user:user assets/input/ /home/user/cell_translocation_analysis/base/input/
COPY --chown=user:user assets/software/ /home/user/cell_translocation_analysis/base/software/
ENV PATH="/opt/cua-server/.venv/bin:/home/user/.local/bin:${PATH}"
RUN echo /usr/lib/jvm/java-11-openjdk-amd64/lib/server > /etc/ld.so.conf.d/cellprofiler-jvm.conf \
    && ldconfig \
    && ln -s lib /opt/cellprofiler-4.2.8/lib64 \
    && chmod 0755 /home/user/cell_translocation_analysis/base/software/python_cell_translocation.sh \
    && mkdir -p /home/user/cell_translocation_analysis/base/output \
        /media/user/data/agenthle/life_sciences/cell_translocation_analysis \
    && ln -s /home/user/cell_translocation_analysis/base /media/user/data/agenthle/life_sciences/cell_translocation_analysis/base \
    && uv python install 3.11.15 3.14.3 \
    && uv venv --python 3.14.3 /opt/cua-server/.venv \
    && uv pip install --python /opt/cua-server/.venv/bin/python numpy==2.4.4 pandas==3.0.2 Pillow==12.2.0 \
    && chown -R user:user /home/user/cell_translocation_analysis /opt/cua-server/.venv /home/user/.cache/uv /home/user/.local
