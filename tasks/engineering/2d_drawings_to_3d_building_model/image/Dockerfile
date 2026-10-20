FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0@sha256:d088f31d9e8eaecd1e14206e3115aae0eed0d19ede64281b3b9ca421e631309a
RUN apt-get update && apt-get install -y --no-install-recommends \
      libgl1 libglu1-mesa libxi6 libxrender1 libxfixes3 libxkbcommon0 libsm6 libice6 \
      libx11-6 libxext6 libxcursor1 libxinerama1 libxrandr2 libxxf86vm1 libxcb1 \
      libfontconfig1 libfreetype6 \
    && rm -rf /var/lib/apt/lists/*
COPY download_blender.py /tmp/download_blender.py
RUN python3 /tmp/download_blender.py \
    && tar -xJf /tmp/blender.tar.xz -C /opt \
    && mv /opt/blender-4.5.1-linux-x64 /opt/blender-4.5.1 \
    && rm /tmp/blender.tar.xz /tmp/download_blender.py
RUN apt-get update && apt-get install -y --no-install-recommends poppler-utils \
    && rm -rf /var/lib/apt/lists/* \
    && ln -s /opt/blender-4.5.1/blender /usr/local/bin/blender
COPY --chown=user:user assets/input/ /home/user/2d_drawings_to_3d_building_model/base/input/
RUN mkdir -p /home/user/2d_drawings_to_3d_building_model/base/output \
    && chown -R user:user /home/user/2d_drawings_to_3d_building_model
