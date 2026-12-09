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

# ---- standard Python packages: identical wherever a Task brings no runtime of its own ----
RUN python -m pip install --no-cache-dir \
        numpy==2.5.4 scipy==1.18.1 pandas==3.1.1 matplotlib==3.11.2 openpyxl==3.1.5 pyyaml==6.0.3
# ---- end of the standard Python packages ----

# Pillow 11.3.0, six 1.17.0 and python-xlib 0.33 came with the base image's /opt/python up to
# 0.1.1, where the accepted runs had them; 0.1.3 no longer ships them, so they are pinned here.
RUN python -m pip install --no-cache-dir pillow==11.3.0 six==1.17.0 python-xlib==0.33 \
    && python -m pip check

# NumPy and SciPy are all the Task needs (sparse matrices, ARPACK eigsh, eigh_tridiagonal): every
# v1.1 run solved with v1.1's NumPy 2.2.6 / SciPy 1.15.3 and installed nothing. No quantum
# framework (QuSpin, QuTiP, NetKet, TeNPy, ALPS) is installed: one call would be the answer.
# The packages' command-line tools live in /opt/python/bin, which is not on the agent's PATH; link
# each one /usr/local/bin does not already have.
RUN for f in /opt/python/bin/*; do n=$(basename "$f"); [ -e "/usr/local/bin/$n" ] || ln -s "$f" "/usr/local/bin/$n"; done \
    && chown -R root:root /usr/local

# BLAS and any worker pools use the 4 CPUs the Task declares, not the Host's cores that nproc and
# os.cpu_count() report in a container.
ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4

# The v1.1 task directory with this rebuild's problem_spec.md (overrides/: v1.1's text with the
# runtime, basis order, energy origin, coefficient layout, E_max, notation and time limit fixed) and
# an empty output/, owned by the agent, directories 0755 and files 0644, every entry at one fixed
# time (2026-10-27 00:00 UTC) so no file stands out by its date. v1.1's encrypted reference archive
# and its empty software/ are left out.
ARG BASE=/media/user/data/agenthle/physical_sciences/exact_diag_heisenberg_j1j2/base
COPY --chown=user:user overrides/ ${BASE}/
RUN chmod -R u=rwX,go=rX ${BASE} \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/physical_sciences \
        /media/user/data/agenthle/physical_sciences/exact_diag_heisenberg_j1j2 ${BASE} \
    && chmod 0755 /media/user /media/user/data /media/user/data/agenthle \
        /media/user/data/agenthle/physical_sciences \
        /media/user/data/agenthle/physical_sciences/exact_diag_heisenberg_j1j2 ${BASE} \
    && test -z "$(find /media/user/data -iname 'reference*' -o -iname '*.7z' -o -name software)" \
    && test -z "$(find ${BASE} -type d ! -perm 0755 -o -type f ! -perm 0644)" \
    && find /media/user/data/agenthle -exec touch -h -d @1793059200 {} +

# Build check, as the agent with a scratch HOME: one Python 3.12 with NumPy 2.5.4 and SciPy 1.18.1,
# no quantum framework, 4 threads, uniform input times, and a small exact diagonalization with
# eigsh against dense eigh. It leaves nothing behind.
COPY smoke_test.py /tmp/smoke/smoke_test.py
RUN smoke=$(mktemp -d) && chown user:user "$smoke" && chmod -R a+rX /tmp/smoke \
    && runuser -u user -- env HOME="$smoke" python /tmp/smoke/smoke_test.py ${BASE} \
    && rm -rf "$smoke" /tmp/smoke \
    && test -z "$(find ${BASE}/output -mindepth 1)" \
    && test -z "$(find /home/user ! -user user)"
