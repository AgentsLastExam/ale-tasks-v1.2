FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
COPY --from=uv /uv /usr/local/bin/uv
COPY cellprofiler.lock.json system-packages.lock.json verify-runtime-assets.py fetch-runtime-assets.py /tmp/

# The v1.1 CellProfiler venv uses Ubuntu's 3.10.12-1~22.04.15 interpreter,
# while its system Python sees Pillow 9.0.1-1ubuntu0.2. Both are official
# Ubuntu snapshot packages and are kept distinct from the venv's dependencies.
RUN python3 /tmp/fetch-runtime-assets.py /tmp/system-packages.lock.json /tmp/system-debs \
    && python3 /tmp/verify-runtime-assets.py /tmp/system-packages.lock.json /tmp/system-debs \
    && sed -i -e 's|http://archive.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20261009T000000Z/|g' \
              -e 's|http://security.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20261009T000000Z/|g' \
              /etc/apt/sources.list \
    && apt-get update -o Acquire::Retries=5 -o Acquire::Check-Valid-Until=false \
    && apt-get install -y -o Acquire::Retries=5 --allow-downgrades --no-install-recommends /tmp/system-debs/*.deb \
       build-essential gfortran pkg-config default-libmysqlclient-dev libopenblas-dev liblapack-dev \
       openjdk-11-jdk-headless python-is-python3 libgtk-3-0 libgl1 libgomp1 \
       libnotify4 libsm6 libxtst6 \
    && rm -rf /var/lib/apt/lists/* /tmp/system-debs

ENV JAVA_HOME=/usr/lib/jvm/java-11-openjdk-amd64
RUN echo /usr/lib/jvm/java-11-openjdk-amd64/lib/server > /etc/ld.so.conf.d/cellprofiler-jvm.conf \
    && ldconfig \
    && uv venv --python /usr/bin/python3.10 /opt/cellprofiler-4.2.8
RUN <<'BUILD'
set -eu
python3 /tmp/fetch-runtime-assets.py /tmp/cellprofiler.lock.json /tmp/packages
python3 /tmp/verify-runtime-assets.py /tmp/cellprofiler.lock.json /tmp/packages
uv pip install --no-index --no-deps --python /opt/cellprofiler-4.2.8/bin/python /tmp/packages/*.whl
/opt/cellprofiler-4.2.8/bin/python -m pip install --no-cache-dir --no-index --no-deps --no-build-isolation /tmp/packages/mysqlclient-1.4.6.tar.gz
/opt/cellprofiler-4.2.8/bin/python -m pip install --no-cache-dir --no-index --no-deps --no-build-isolation /tmp/packages/python_javabridge-4.0.5.tar.gz
/opt/cellprofiler-4.2.8/bin/python -m pip install --no-cache-dir --no-index --no-deps --no-build-isolation /tmp/packages/scikit-learn-0.24.2.tar.gz
/opt/cellprofiler-4.2.8/bin/python -m pip install --no-cache-dir --no-index --no-deps --no-build-isolation /tmp/packages/scikit-image-0.18.3.tar.gz
/opt/cellprofiler-4.2.8/bin/python - <<'LOCKCHECK'
import importlib.metadata, json
for p in json.load(open('/tmp/cellprofiler.lock.json'))['packages']:
    assert importlib.metadata.version(p['name']) == p['version'], p['name']
LOCKCHECK
rm -rf /tmp/packages
BUILD

ENV PATH="/opt/cua-server/.venv/bin:/home/user/.local/bin:${PATH}"
RUN uv python install 3.14.3 \
    && uv venv --python 3.14.3 /opt/cua-server/.venv \
    && uv pip install --python /opt/cua-server/.venv/bin/python numpy==2.4.4 pandas==3.0.2 Pillow==12.2.0 \
    && chown -R user:user /opt/cua-server/.venv /home/user/.cache/uv /home/user/.local
# Preserve the original task image's system-Python packages and PIL priority.
USER user
RUN uv pip install --python /usr/bin/python3 --target /home/user/.local/lib/python3.10/site-packages \
    numpy==2.2.6 scipy==1.15.3 scikit-image==0.25.2 \
    networkx==3.4.2 imageio==2.37.3 tifffile==2025.5.10 \
    lazy-loader==0.5 packaging==26.2 matplotlib==3.10.9 \
    && rm -rf /home/user/.local/lib/python3.10/site-packages/PIL \
              /home/user/.local/lib/python3.10/site-packages/pillow-*.dist-info \
              /home/user/.local/lib/python3.10/site-packages/pillow.libs
USER root
COPY --chown=user:user assets/input/ /home/user/yeast_colony_detection/base/input/
COPY --chown=user:user assets/software/ /home/user/yeast_colony_detection/base/software/
RUN chmod 0755 /home/user/yeast_colony_detection/base/software/cellprofiler \
    && mkdir -p /home/user/yeast_colony_detection/base/output \
    && chown -R user:user /home/user/yeast_colony_detection/base
