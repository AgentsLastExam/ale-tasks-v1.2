FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

# Preserve system-Python image analysis and the CellProfiler environment from
# the v1.1 VM; the two Python installations have different package sets.
RUN sed -i -e 's|http://archive.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20261009T000000Z/|g' \
           -e 's|http://security.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20261009T000000Z/|g' \
           /etc/apt/sources.list \
    && apt-get update -o Acquire::Check-Valid-Until=false \
    && apt-get install -y --no-install-recommends libjpeg-turbo8 libopenjp2-7 libimagequant0 libtiff5 libxcb1 \
       python-is-python3 openjdk-11-jre-headless libgtk-3-0 libgl1 libgomp1 \
       libnotify4 libsm6 libxtst6 \
    && rm -rf /var/lib/apt/lists/*
COPY assets/uv /usr/local/bin/uv
COPY assets/cellprofiler/ /opt/cellprofiler-4.2.8/
COPY assets/PIL/ /usr/lib/python3/dist-packages/PIL/
COPY --chown=user:user assets/input/ /home/user/yeast_colony_detection/base/input/
COPY --chown=user:user assets/software/ /home/user/yeast_colony_detection/base/software/
ENV PATH="/opt/cua-server/.venv/bin:/home/user/.local/bin:${PATH}"
RUN echo /usr/lib/jvm/java-11-openjdk-amd64/lib/server > /etc/ld.so.conf.d/cellprofiler-jvm.conf \
    && ldconfig \
    && ln -s lib /opt/cellprofiler-4.2.8/lib64 \
    && chmod 0755 /home/user/yeast_colony_detection/base/software/cellprofiler \
    && mkdir -p /home/user/yeast_colony_detection/base/output \
    && chown -R user:user /home/user/yeast_colony_detection/base \
    && uv python install 3.14.3 \
    && uv venv --python 3.14.3 /opt/cua-server/.venv \
    && uv pip install --python /opt/cua-server/.venv/bin/python numpy==2.4.4 pandas==3.0.2 Pillow==12.2.0 \
    && chown -R user:user /opt/cua-server/.venv /home/user/.cache/uv /home/user/.local
# Historical /usr/bin/python3 sees the following user-site packages in the VM.
USER user
RUN uv pip install --python /usr/bin/python3 --target /home/user/.local/lib/python3.10/site-packages \
    numpy==2.2.6 scipy==1.15.3 scikit-image==0.25.2 \
    networkx==3.4.2 imageio==2.37.3 tifffile==2025.5.10 \
    lazy-loader==0.5 packaging==26.2 matplotlib==3.10.9 \
    && rm -rf /home/user/.local/lib/python3.10/site-packages/PIL \
              /home/user/.local/lib/python3.10/site-packages/pillow-*.dist-info \
              /home/user/.local/lib/python3.10/site-packages/pillow.libs
USER root
