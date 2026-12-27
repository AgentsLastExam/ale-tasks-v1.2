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

# The Task's runtime in the system Python: v1.1's input/runtime_env/uv.lock for Linux at its
# versions (Stim 1.15.0, ldpc 2.4.1, NetworkX 3.6.1, NumPy 2.5.2, SciPy 1.18.1, pandas 3.0.1,
# Matplotlib 3.10.8, PyMatching 2.4.0, sinter 1.16.0 and the rest), with QUITS 1.0.0 built from
# its Git commit 1ccfccf, so its source (cardinal.py, edge_coloration.py, ...) is in
# site-packages; and mpmath 1.3.0, which v1.1's VM system Python had. v1.1's runs built this
# environment with uv sync over the network. The console scripts the install adds (pytest, f2py,
# fonttools, ...) are linked into /usr/local/bin, since /opt/python/bin is not on the agent's PATH.
COPY requirements.txt /tmp/requirements.txt
RUN ls /opt/python/bin | sort > /tmp/bin-before \
    && python -m pip install --no-cache-dir -r /tmp/requirements.txt \
    && python -m pip check \
    && ls /opt/python/bin | sort > /tmp/bin-after \
    && for f in $(comm -13 /tmp/bin-before /tmp/bin-after); do \
        if [ -f "/opt/python/bin/$f" ] && [ -x "/opt/python/bin/$f" ]; then ln -s "/opt/python/bin/$f" "/usr/local/bin/$f"; fi; \
    done \
    && rm /tmp/requirements.txt /tmp/bin-before /tmp/bin-after \
    && chown -R root:root /usr/local

# Numerical libraries use the 4 CPUs the Task declares, not the host's cores.
ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4

# The v1.1 task directory: input/ from the v1.1 data release (the notes, grid, experiment
# conditions, the supplied decoder fd_wrapper.py, fast_decoder.c and fast_decoder.so, and the
# runtime manifest runtime_env/ with its uv.lock), with this rebuild's task_description.txt and
# software/README.txt from overrides/, and an empty output/. Owned by the agent, directories 0755,
# files 0644 and the decoder library 0755. v1.1's reference.7z is left out.
ARG BASE=/media/user/data/agenthle/computing_math/clustered_cyclic_code_circuit_level_simulation/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN chmod -R u=rwX,go=rX ${BASE} \
    && chmod 0755 ${BASE}/input/fast_decoder.so \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/computing_math \
        /media/user/data/agenthle/computing_math/clustered_cyclic_code_circuit_level_simulation ${BASE}

# Build check, offline and as the agent with a scratch HOME: the pinned versions, a QUITS cardinal
# memory circuit of a small hypergraph-product code sampled with Stim and decoded on its full DEM
# with the supplied FastBpOsd and with ldpc, fd_wrapper compiling fast_decoder.c with cc, and the
# programs v1.1's runs used on PATH. Nothing is left in /home/user or input/.
COPY smoke_test.py /tmp/smoke_test.py
RUN --network=none smoke=$(mktemp -d) && chown user:user "$smoke" \
    && runuser -u user -- env HOME="$smoke" MPLCONFIGDIR="$smoke/mpl" XDG_CACHE_HOME="$smoke/cache" \
        PYTHONDONTWRITEBYTECODE=1 PATH="/usr/local/bin:/usr/bin:/bin" python3 /tmp/smoke_test.py ${BASE} \
    && rm -rf "$smoke" /tmp/smoke_test.py \
    && test -z "$(find /home/user ! -user user)" \
    && test -z "$(find ${BASE} -name __pycache__)"
