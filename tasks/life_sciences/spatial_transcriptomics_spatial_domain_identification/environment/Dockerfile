FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# ---- common tools: identical in every v1.1 Linux Task, so Docker builds them once ----
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        file unzip zip p7zip-full xz-utils bzip2 jq bc ripgrep tree sqlite3 poppler-utils \
        xdotool wmctrl xxd time \
    && rm -rf /var/lib/apt/lists/* \
    && ln -s /opt/python/bin/python3 /usr/local/bin/python \
    && ln -s /opt/python/bin/pip3 /usr/local/bin/pip \
    && chown -R root:root /usr/local
# ---- end of the common tools ----

# The Task's runtime in the system Python 3.12: v1.1's input/runtime_env/uv.lock (Scanpy 1.11.5,
# Squidpy 1.6.6, AnnData 0.12.11, scikit-learn 1.8.0, umap-learn 0.5.12, igraph, leidenalg and
# the rest) with setuptools 80.9.0, scikit-misc 0.5.3 and CPU PyTorch 2.11.0, which v1.1's VM
# had in its system Python; see requirements.txt. The packages' command-line tools (and
# python3.12, the same interpreter) are linked into /usr/local/bin, on the agent's PATH.
COPY requirements.txt /tmp/requirements.txt
RUN python -m pip install --no-cache-dir --no-deps -r /tmp/requirements.txt \
    && python -m pip install --no-cache-dir --no-deps \
        --index-url https://download.pytorch.org/whl/cpu torch==2.11.0+cpu \
    && python -m pip check \
    && rm /tmp/requirements.txt \
    && for tool in /opt/python/bin/*; do \
        [ -e "/usr/local/bin/${tool##*/}" ] || ln -s "$tool" "/usr/local/bin/${tool##*/}"; \
    done \
    && chown -R root:root /usr/local

# Thread pools follow the 4 CPUs: under a CPU quota the container sees the Host's cores, and
# NumPy's OpenBLAS (64 threads) and Numba, under UMAP and pynndescent (128), would size from them.
ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 NUMBA_NUM_THREADS=4

# The v1.1 task directory: input/data is v1.1's release (assets), with each slice's features.tsv
# replaced by the 10x three-column table (Ensembl ID, gene symbol, feature type) of the same
# genes in the same order, from the public spatialLIBD files; v1.1 shipped the ID column only.
# README.md and task_prompt.md are corrected (overrides/). v1.1's input/runtime_env/,
# software/ wrappers and encrypted reference.7z are left out.
ARG BASE=/media/user/data/agenthle/life_sciences/spatial_transcriptomics_spatial_domain_identification/base
COPY --chown=user:user assets/base/input/data/ ${BASE}/input/data/
COPY --chown=user:user overrides/ ${BASE}/
COPY --chown=user:user features.tsv /tmp/features.tsv
RUN set -e; \
    for d in ${BASE}/input/data/*/; do \
        cut -f1 /tmp/features.tsv | cmp -s - "$d/features.tsv" \
            || { echo "gene order differs in $d" >&2; exit 1; }; \
        install -o user -g user -m 0644 /tmp/features.tsv "$d/features.tsv"; \
    done; \
    rm /tmp/features.tsv; \
    install -d -o user -g user -m 0755 ${BASE}/output; \
    chown user:user /media/user/data/agenthle /media/user/data/agenthle/life_sciences \
        /media/user/data/agenthle/life_sciences/spatial_transcriptomics_spatial_domain_identification ${BASE}; \
    find /media/user/data/agenthle -type d -exec chmod 0755 {} +; \
    find ${BASE} -type f -exec chmod 0644 {} +

# Smoke test as the agent account with a scratch home: the stack imports and runs on one slice.
COPY smoke_test.py /tmp/smoke_test.py
RUN runuser -u user -- env HOME=/tmp/smoke-home MPLBACKEND=Agg python /tmp/smoke_test.py ${BASE} \
    && rm -rf /tmp/smoke_test.py /tmp/smoke-home
