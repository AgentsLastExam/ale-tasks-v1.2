FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY assets/micromamba /usr/local/bin/micromamba
COPY assets/rtplan-linux-64.lock /tmp/rtplan-linux-64.lock
COPY assets/python-requirements.txt /tmp/python-requirements.txt
ENV MAMBA_ROOT_PREFIX=/opt/micromamba
RUN chmod +x /usr/local/bin/micromamba \
    && micromamba create -y -p /opt/rtplan-matrad --file /tmp/rtplan-linux-64.lock \
    && /opt/rtplan-matrad/bin/python -m pip install --no-cache-dir -r /tmp/python-requirements.txt \
    && micromamba clean --all --yes \
    && rm /tmp/rtplan-linux-64.lock /tmp/python-requirements.txt
ENV OCTAVE_HOME=/opt/rtplan-matrad OCTAVE_BIN=/opt/rtplan-matrad/bin/octave
