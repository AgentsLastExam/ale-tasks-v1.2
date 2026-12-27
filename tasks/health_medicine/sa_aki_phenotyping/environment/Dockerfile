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

# The v1.1 task directory: input/ from the v1.1 data release (assets/base, unchanged), owned by
# the agent, with this rebuild's 24 edited tables laid over it (assets/patched, made by the build's
# patch_data.py; what changed and why is in task.toml's conversion_notes) and without the
# discharge notes, which stated the answer. Directories 0755, files 0644.
ARG BASE=/media/user/data/agenthle/health_medicine/sa_aki_phenotyping/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user assets/patched/input/ ${BASE}/input/
RUN --mount=type=bind,source=stage.py,target=/tmp/stage.py \
    python3 /tmp/stage.py ${BASE}/input/mimic_synthetic
RUN rm ${BASE}/input/mimic_synthetic/note/discharge.csv.gz ${BASE}/input/mimic_synthetic/note/discharge_detail.csv.gz \
    && chmod -R u=rwX,go=rX ${BASE} \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/health_medicine \
        /media/user/data/agenthle/health_medicine/sa_aki_phenotyping ${BASE}

# Smoke test with a scratch HOME: pandas reads every staged table.
RUN HOME=/tmp/smoke-home python3 -c "import glob, numpy, pandas; \
fs = sorted(glob.glob('${BASE}/input/mimic_synthetic/*/*.csv.gz')); \
n = sum(len(pandas.read_csv(f, low_memory=False)) for f in fs); \
assert len(fs) == 33, len(fs); print('pandas', pandas.__version__, 'numpy', numpy.__version__, len(fs), 'tables', n, 'rows')" \
    && rm -rf /tmp/smoke-home
