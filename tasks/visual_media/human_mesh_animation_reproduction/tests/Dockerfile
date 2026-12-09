FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# Blender 5.0.1, the solver's build, opens and evaluates the submitted scene. The base image has
# the X, GL and xz libraries it loads.
ARG BLENDER_URL=https://download.blender.org/release/Blender5.0/blender-5.0.1-linux-x64.tar.xz
ARG BLENDER_SHA256=8019580ee1b7262e505f4196a00237ccf743c88d205b38d34201510676e60b09
RUN curl -fsSL --retry 5 -o /tmp/blender.tar.xz "$BLENDER_URL" \
    && echo "$BLENDER_SHA256  /tmp/blender.tar.xz" | sha256sum -c - \
    && tar -xJf /tmp/blender.tar.xz -C /opt \
    && mv /opt/blender-5.0.1-linux-x64 /opt/blender-5.0.1 \
    && rm /tmp/blender.tar.xz \
    && chown -R root:root /opt/blender-5.0.1 \
    && chmod -R u+rwX,go+rX,go-w /opt/blender-5.0.1

# The scorer: NumPy, and libigl for exact point-to-surface distances.
RUN python3 -m pip install --no-cache-dir numpy==2.5.4 scipy==1.18.1 libigl==2.6.3 \
    && python3 -c "import igl, numpy; print(igl.point_mesh_squared_distance)"
