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

# The Task's runtime in the agent's Python, offline: v1.1's input/runtime_env/uv.lock as resolved for
# Python 3.12 (Scanpy 1.10.4, AnnData 0.10.9, harmonypy 0.0.10, NumPy 1.26.4 and the rest of the lock),
# which every tool-using v1.1 run installed with uv over the network, plus python-igraph 0.11.9 and
# leidenalg 0.10.2 for Scanpy's Leiden clustering (9 v1.1 configurations installed them, 3 hit them
# missing) and scikit-misc 0.5.3 for the seurat_v3 gene selection (1 hit it missing), and
# python-xlib 0.33, which the base image's /opt/python carried up to 0.1.1 (the accepted runs had
# it) and 0.1.3 no longer ships. No reference atlas, CELLxGENE, popV or CellTypist model.
RUN python -m pip install --no-cache-dir \
        anndata==0.10.9 array-api-compat==1.14.0 contourpy==1.3.3 cycler==0.12.1 fonttools==4.62.1 \
        h5py==3.16.0 harmonypy==0.0.10 joblib==1.5.3 kiwisolver==1.5.0 legacy-api-wrap==1.5 \
        llvmlite==0.47.0 matplotlib==3.9.4 natsort==8.4.0 networkx==3.6.1 numba==0.65.0 numpy==1.26.4 \
        packaging==26.0 pandas==2.2.3 patsy==1.0.2 pillow==12.2.0 pynndescent==0.6.0 pyparsing==3.3.2 \
        python-dateutil==2.9.0.post0 pytz==2026.1.post1 scanpy==1.10.4 scikit-learn==1.5.2 scipy==1.14.1 \
        seaborn==0.13.2 session-info==1.0.1 six==1.17.0 statsmodels==0.14.6 stdlib-list==0.12.0 \
        threadpoolctl==3.6.0 tqdm==4.67.3 typing-extensions==4.15.0 tzdata==2026.1 umap-learn==0.5.7 \
        igraph==0.11.9 texttable==1.7.4 leidenalg==0.10.2 scikit-misc==0.5.3 python-xlib==0.33 \
    && python -m pip check

# The packages' command-line tools (f2py, numba, tqdm, ...) live in /opt/python/bin, which is not on
# the agent's PATH; link each one that /usr/local/bin does not already have.
RUN for f in /opt/python/bin/*; do n=$(basename "$f"); [ -e "/usr/local/bin/$n" ] || ln -s "$f" "/usr/local/bin/$n"; done \
    && chown -R root:root /usr/local

# Numerical libraries, Numba (Scanpy's neighbours and UMAP) and joblib use the 4 CPUs the Task
# declares, not the Host's cores that os.cpu_count() reports.
ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 NUMBA_NUM_THREADS=4 LOKY_MAX_CPU_COUNT=4

# The v1.1 task directory: input/ with v1.1's AnnData file and allowed_labels.txt unchanged, plus the
# label definitions (overrides/input/label_definitions.tsv), and an empty output/. v1.1's input.txt,
# runtime_env/ and software/ described the uv setup and are left out; no reference. The inputs are
# copied from bind mounts in the same RUN that sets owners, modes and one fixed modification time for
# every entry of the task directory, so no file stands out by its date. Owned by the agent;
# directories 0755 and files 0644.
ARG BASE=/media/user/data/agenthle/life_sciences/tms_marrow_cell_type_annotation_instance_1/base
RUN --mount=type=bind,source=assets/base/input,target=/tmp/stage \
    --mount=type=bind,source=overrides/input,target=/tmp/overrides \
    install -d -m 0755 ${BASE}/input ${BASE}/output \
    && cp /tmp/stage/tms_marrow_unlabeled.h5ad /tmp/stage/allowed_labels.txt ${BASE}/input/ \
    && cp /tmp/overrides/label_definitions.tsv ${BASE}/input/ \
    && printf '%s\n' \
        "af6e51452d85e63120592c6d3a1d5801caaa8a731defc1c5fc98834aa05d0ed4  ${BASE}/input/tms_marrow_unlabeled.h5ad" \
        "6b63ce68a7f9ed1b3539e1ff10379ae5f0f85c4d3892764f1c6a12da6ed5a2ca  ${BASE}/input/allowed_labels.txt" \
        "54802affe5740f89e7b055760f13746c79eaf09cdc3bfa97ba2f66edfa9fee59  ${BASE}/input/label_definitions.tsv" \
        | sha256sum -c --quiet - \
    && [ "$(find ${BASE} -mindepth 1 | wc -l)" = 5 ] \
    && test -z "$(find /media/user/data -iname '*reference*' -o -iname '*ground_truth*' -o -iname '*.7z')" \
    && find ${BASE} -type d -exec chmod 0755 {} + \
    && find ${BASE} -type f -exec chmod 0644 {} + \
    && chown -R user:user ${BASE} \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/life_sciences \
        /media/user/data/agenthle/life_sciences/tms_marrow_cell_type_annotation_instance_1 \
    && chmod 0755 /media/user /media/user/data /media/user/data/agenthle /media/user/data/agenthle/life_sciences \
        /media/user/data/agenthle/life_sciences/tms_marrow_cell_type_annotation_instance_1 \
    && find ${BASE} -exec touch -h -d @1793059200 {} + \
    && test "$(find ${BASE} -printf '%T@\n' | sort -u)" = 1793059200.0000000000

# Build check, as the agent with a scratch HOME: the packages import at their versions and use 4
# threads, the inputs read, and a small Scanpy workflow runs (normalisation, both gene selections,
# PCA, Harmony, neighbours, Leiden, UMAP, marker ranking, a saved figure). It leaves nothing behind
# and changes no date in the task directory.
COPY smoke_test.py /tmp/smoke/smoke_test.py
RUN smoke=$(mktemp -d) && chown user:user "$smoke" && chmod -R a+rX /tmp/smoke \
    && runuser -u user -- env HOME="$smoke" MPLCONFIGDIR="$smoke/mpl" NUMBA_CACHE_DIR="$smoke/numba" \
        python /tmp/smoke/smoke_test.py ${BASE} \
    && rm -rf "$smoke" /tmp/smoke \
    && test -z "$(find ${BASE}/output -mindepth 1)" \
    && test "$(find ${BASE} -printf '%T@\n' | sort -u)" = 1793059200.0000000000 \
    && test -z "$(find /home/user ! -user user)"
