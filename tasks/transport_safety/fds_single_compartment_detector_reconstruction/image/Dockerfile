FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0 AS fds-release
COPY asset-sources.json fetch-fds-public.py /tmp/
COPY fds-installation-metadata/ /tmp/fds-installation-metadata/
RUN python3 /tmp/fetch-fds-public.py /tmp/asset-sources.json /tmp/fds-installation-metadata /tmp/fds-public

FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
RUN sed -i -e 's|http://archive.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20261009T000000Z/|g' \
           -e 's|http://security.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20261009T000000Z/|g' /etc/apt/sources.list \
    && apt-get update -o Acquire::Check-Valid-Until=false \
    && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends libglu1-mesa \
    && rm -rf /var/lib/apt/lists/*
COPY --from=uv /uv /usr/local/bin/uv
COPY --from=fds-release /tmp/fds-public/fds-smv/ /opt/fds-smv-6.10.1/
COPY --chown=user:user assets/input/ /home/user/fds_single_compartment_detector_reconstruction/base/input/
COPY --chown=user:user assets/software/ /home/user/fds_single_compartment_detector_reconstruction/base/software/
ENV PATH="/opt/cua-server/.venv/bin:/home/user/.local/bin:${PATH}"
RUN --mount=type=bind,from=fds-release,source=/tmp/fds-public/python314.tar.gz,target=/tmp/ale-python314.tar.gz,readonly \
    mkdir -p /tmp/python-mirror/20260325 \
    && ln -s /tmp/ale-python314.tar.gz /tmp/python-mirror/20260325/cpython-3.14.3+20260325-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz \
    && mkdir -p /home/user/fds_single_compartment_detector_reconstruction/base/output \
    /media/user/data/agenthle/transport_safety/fds_single_compartment_detector_reconstruction \
    && ln -s /home/user/fds_single_compartment_detector_reconstruction/base /media/user/data/agenthle/transport_safety/fds_single_compartment_detector_reconstruction/base \
    && chmod 0755 /home/user/fds_single_compartment_detector_reconstruction/base/software/fds /home/user/fds_single_compartment_detector_reconstruction/base/software/smokeview \
    && uv python install --mirror file:///tmp/python-mirror 3.14.3 \
    && echo '3c5fd2caadada58c68c7ad95ca9003b32602aa81e5ea606caeb3e5da55bf7169  /home/user/.local/share/uv/python/cpython-3.14.3-linux-x86_64-gnu/bin/python3.14' | sha256sum -c - \
    && echo '75ac7b50aa54a68720661d041a41d4c1b147ac1ac8eafc03aacb62bd0ac828d5  /home/user/.local/share/uv/python/cpython-3.14.3-linux-x86_64-gnu/lib/python3.14/_sysconfigdata__linux_x86_64-linux-gnu.py' | sha256sum -c - \
    && uv venv --python 3.14.3 /opt/cua-server/.venv \
    && rm -rf /tmp/python-mirror \
    && chown -R user:user /home/user/fds_single_compartment_detector_reconstruction /opt/cua-server/.venv /home/user/.cache/uv /home/user/.local
