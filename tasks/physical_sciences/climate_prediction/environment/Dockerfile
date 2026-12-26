FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# ---- common tools: identical in every v1.1 Linux Task, so Docker builds them once ----
# One Python for the agent: python, python3 and pip are the base's /opt/python 3.12.
# /usr/local goes back to root: the base leaves it to the agent account, and root's PATH
# finds python3 there (AgentsLastExam/ale#135).
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        file unzip zip p7zip-full xz-utils bzip2 jq bc ripgrep tree sqlite3 poppler-utils \
        xdotool wmctrl xxd time \
    && rm -rf /var/lib/apt/lists/* \
    && ln -s /opt/python/bin/python3 /usr/local/bin/python \
    && ln -s /opt/python/bin/pip3 /usr/local/bin/pip \
    && chown -R root:root /usr/local
# ---- end of the common tools ----

# The Task brings its own runtime in place of the standard Python packages: the 49 packages
# v1.1's input/runtime_env/uv.lock resolves to for CPython 3.12 on Linux, at their locked
# versions (what its bootstrap's `uv sync` installed in every v1.1 run: NumPy 1.26.4,
# xarray 2025.12.0, zarr 2.18.7, PyTorch 2.6.0 CPU, Lightning 2.6.1 and the rest), with
# setuptools at the lock's 82.0.1 (PyTorch requires it on 3.12), installed into /opt/python,
# where v1.1 had uv download them at first use. SciPy 1.15.3 and scikit-learn 1.7.2 (with
# joblib and threadpoolctl), the versions v1.1's VM had, are added: four v1.1 runs reached for
# SciPy. No other NumPy is installed.
RUN python -m pip install --no-cache-dir \
        --index-url https://download.pytorch.org/whl/cpu --extra-index-url https://pypi.org/simple \
        aiohappyeyeballs==2.6.1 aiohttp==3.13.5 aiosignal==1.4.0 asciitree==0.3.3 attrs==26.1.0 \
        cftime==1.6.5 click==8.3.2 cloudpickle==3.1.2 dask==2025.12.0 deprecated==1.3.1 einops==0.8.2 \
        fasteners==0.20 filelock==3.28.0 frozenlist==1.8.0 fsspec==2026.3.0 idna==3.11 \
        importlib-metadata==9.0.0 jinja2==3.1.6 lightning==2.6.1 lightning-utilities==0.15.3 \
        locket==1.0.0 markupsafe==3.0.3 mpmath==1.3.0 multidict==6.7.1 networkx==3.6.1 \
        numcodecs==0.15.1 numpy==1.26.4 packaging==26.1 pandas==2.3.3 partd==1.4.2 propcache==0.4.1 \
        pyarrow==19.0.1 python-dateutil==2.9.0.post0 pytorch-lightning==2.6.1 pytz==2026.1.post1 \
        pyyaml==6.0.3 six==1.17.0 sympy==1.13.1 toolz==1.1.0 torch==2.6.0+cpu torchmetrics==1.9.0 \
        tqdm==4.67.3 typing-extensions==4.15.0 tzdata==2026.1 wrapt==2.1.2 xarray==2025.12.0 \
        yarl==1.23.0 zarr==2.18.7 zipp==3.23.1 \
        setuptools==82.0.1 \
        scipy==1.15.3 scikit-learn==1.7.2 joblib==1.5.3 threadpoolctl==3.6.0 \
    && python -m pip check

# The v1.1 task directory, owned by the agent: input/ from the v1.1 data release with ssp245's
# tas and pr masked as NaN for months 0-900 too (v1.1 had zeros there), and the overrides:
# Starter.md and task_prompt.md (masking, prediction units, the Starter's example ID),
# output_contract.json (adds the three tensors' shapes and channel order), data.zarr's lon chunk
# (the 2-D lon's first column, 91.875 in v1.1, corrected to x's 1.875) and the two software/
# wrappers, which now check and run the system Python, where v1.1's ran uv over the network
# inside output/. v1.1's encrypted reference archive is not staged.
ARG BASE=/media/user/data/agenthle/physical_sciences/climate_prediction/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN jq 'del(.normalization)' "${BASE}/input/metadata.json" > "${BASE}/summary.json" \
    && cat "${BASE}/summary.json" > "${BASE}/input/metadata.json" \
    && rm "${BASE}/summary.json"
RUN install -d -o user -g user ${BASE}/output \
    && find ${BASE} -type d ! -perm 0755 -exec chmod 0755 {} + \
    && find ${BASE} -type f ! -perm 0644 -exec chmod 0644 {} + \
    && chmod 0755 ${BASE}/software/bootstrap_runtime.sh ${BASE}/software/python_with_task_deps.sh \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/physical_sciences \
        /media/user/data/agenthle/physical_sciences/climate_prediction ${BASE}

# Build check: the locked versions, one NumPy, the wrappers, data.zarr as the instruction reads
# it (lon and lat equal to x and y), and a PyTorch Lightning fit on the CPU. HOME is a scratch
# directory, so the check leaves no root-owned cache in /home/user.
COPY smoke_test.py /tmp/smoke_test.py
RUN mkdir /tmp/smoke-home \
    && cd /tmp/smoke-home \
    && HOME=/tmp/smoke-home python /tmp/smoke_test.py ${BASE} \
    && rm -rf /tmp/smoke-home /tmp/smoke_test.py
