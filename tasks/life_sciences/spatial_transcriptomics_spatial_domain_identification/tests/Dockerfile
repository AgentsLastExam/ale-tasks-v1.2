FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3
COPY offline.py /opt/offline.py
RUN chmod 0444 /opt/offline.py
COPY requirements.txt /tmp/replay.txt
RUN python3 -m pip install --no-cache-dir --no-deps -r /tmp/replay.txt \
    && python3 -m pip check && command -v setpriv && command -v prlimit \
    && chown -R root:root /usr/local
COPY assets/replay/151673/ /opt/slice151673/
COPY assets/replay/updated-features.tsv /opt/slice151673/features.tsv
RUN chmod -R a+rX /opt/slice151673
ENV OMP_NUM_THREADS=1 MKL_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 NUMBA_NUM_THREADS=1
