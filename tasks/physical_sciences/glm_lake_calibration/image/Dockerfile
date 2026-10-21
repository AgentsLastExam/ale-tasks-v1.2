FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0 AS release
COPY archive_tools.py release-file-sha256.json /tmp/glm-archive/
COPY assets/release.tar /tmp/glm-archive/release.tar
RUN python3 /tmp/glm-archive/archive_tools.py image /tmp/glm-archive/release.tar /tmp/glm-release /tmp/glm-archive/release-file-sha256.json

FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

RUN set -eu; \
    curl -fLsS --retry 3 --connect-timeout 20 https://github.com/astral-sh/uv/releases/download/0.11.3/uv-x86_64-unknown-linux-gnu.tar.gz -o /tmp/uv-release.tar.gz; \
    echo "c0f3236f146e55472663cfbcc9be3042a9f1092275bbe3fe2a56a6cbfd3da5ce  /tmp/uv-release.tar.gz" | sha256sum -c -; \
    tar -xzOf /tmp/uv-release.tar.gz uv-x86_64-unknown-linux-gnu/uv > /usr/local/bin/uv; \
    echo "fa5fc652fa5ed5b44fa8e7dda507f27975c02f59643787fd8ab4bf36f1ba7438  /usr/local/bin/uv" | sha256sum -c -; \
    chmod 0755 /usr/local/bin/uv; \
    rm /tmp/uv-release.tar.gz

RUN sed -i -e 's|http://archive.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20261009T000000Z/|g' \
           -e 's|http://security.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20261009T000000Z/|g' \
           /etc/apt/sources.list \
    && apt-get update -o Acquire::Check-Valid-Until=false \
    && apt-get install -y --no-install-recommends python-is-python3 \
    && rm -rf /var/lib/apt/lists/*
COPY assets/libgfortran.so.5 /usr/lib/x86_64-linux-gnu/libgfortran.so.5
COPY --from=release --chown=user:user /tmp/glm-release/input/ /home/user/glm_lake_calibration/base/input/
COPY --from=release --chown=user:user /tmp/glm-release/software/ /home/user/glm_lake_calibration/base/software/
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
