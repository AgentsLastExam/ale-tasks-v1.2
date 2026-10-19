FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
RUN apt-get update && apt-get install -y --no-install-recommends \
      libgl1 libglu1-mesa libxi6 libxrender1 libxfixes3 libxkbcommon0 libsm6 libice6 \
      libx11-6 libxext6 libxcursor1 libxinerama1 libxrandr2 libxxf86vm1 libxcb1 \
      libfontconfig1 libfreetype6 poppler-utils \
    && rm -rf /var/lib/apt/lists/*
RUN --mount=type=bind,source=assets/blender-4.5.1-linux-x64.tar.xz,target=/tmp/blender.tar.xz,readonly \
    tar -xJf /tmp/blender.tar.xz -C /opt \
    && mv /opt/blender-4.5.1-linux-x64 /opt/blender-4.5.1 \
    && ln -s /opt/blender-4.5.1/blender /usr/local/bin/blender
COPY --chown=user:user assets/input/ /home/user/2d_drawings_to_3d_building_model/base/input/
RUN mkdir -p /home/user/2d_drawings_to_3d_building_model/base/output \
    && chown -R user:user /home/user/2d_drawings_to_3d_building_model
