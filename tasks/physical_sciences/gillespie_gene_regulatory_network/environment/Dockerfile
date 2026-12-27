FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# ---- common tools: identical in every v1.1 Linux Task, so Docker builds them once ----
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        file unzip zip p7zip-full xz-utils bzip2 jq bc ripgrep tree sqlite3 poppler-utils \
        xdotool wmctrl xxd time libseccomp2 \
    && rm -rf /var/lib/apt/lists/* \
    && ln -s /opt/python/bin/python3 /usr/local/bin/python \
    && ln -s /opt/python/bin/pip3 /usr/local/bin/pip \
    && chown -R root:root /usr/local
# ---- end of the common tools ----

# The Task's runtime in the agent's Python: v1.1's input/runtime_env/uv.lock, which holds NumPy
# only (2.4.4 for Python >= 3.11; all 31 v1.1 runs used 2.4.4), installed from the lock's own
# wheel and hash. v1.1 had the agent build this environment with `uv sync` over the network into
# input/; there is no uv here. The standard package set is not installed: its SciPy is banned by
# the Task.
COPY requirements.txt /tmp/requirements.txt
RUN python -m pip install --no-cache-dir --only-binary :all: --require-hashes -r /tmp/requirements.txt \
    && python -m pip check && rm /tmp/requirements.txt

# NumPy's command-line tools (f2py, numpy-config) live in /opt/python/bin, which is not on the
# agent's PATH; link each one that /usr/local/bin does not already have.
RUN for f in /opt/python/bin/*; do n=$(basename "$f"); [ -e "/usr/local/bin/$n" ] || ln -s "$f" "/usr/local/bin/$n"; done \
    && chown -R root:root /usr/local

# Process pools and BLAS use the 4 CPUs the Task declares, not the Host's cores that
# os.cpu_count() reports.
ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4

# The v1.1 task directory with this rebuild's problem_spec.md (overrides/; v1.1's text plus the
# conventions the rebuild states), an empty output/, owned by the agent, directories 0755 and
# files 0644, every entry at one fixed time. v1.1's input/runtime_env/ (the uv project) and its
# encrypted reference archive are left out.
ARG BASE=/media/user/data/agenthle/physical_sciences/gillespie_gene_regulatory_network/base
COPY --chown=user:user overrides/ ${BASE}/
RUN chmod -R u=rwX,go=rX ${BASE} \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/physical_sciences \
        /media/user/data/agenthle/physical_sciences/gillespie_gene_regulatory_network ${BASE} \
    && chmod 0755 /media/user /media/user/data /media/user/data/agenthle \
        /media/user/data/agenthle/physical_sciences \
        /media/user/data/agenthle/physical_sciences/gillespie_gene_regulatory_network ${BASE} \
    && test -z "$(find /media/user/data -iname 'reference*' -o -iname '*.7z')" \
    && test -z "$(find ${BASE} -type d ! -perm 0755 -o -type f ! -perm 0644)" \
    && find /media/user/data/agenthle -exec touch -h -d @1793059200 {} +

# Build check, as the agent with a scratch HOME: one Python 3.12 with NumPy 2.4.4 and nothing
# banned, 4 threads, uniform input times, and a short exact SSA run with default_rng. It leaves
# nothing behind.
COPY smoke_test.py /tmp/smoke/smoke_test.py
RUN smoke=$(mktemp -d) && chown user:user "$smoke" && chmod -R a+rX /tmp/smoke \
    && runuser -u user -- env HOME="$smoke" python /tmp/smoke/smoke_test.py ${BASE} \
    && rm -rf "$smoke" /tmp/smoke \
    && test -z "$(find ${BASE}/output -mindepth 1)" \
    && test -z "$(find /home/user ! -user user)"
