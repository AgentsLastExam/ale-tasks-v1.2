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

# The task's runtime in the system Python: v1.1's input/runtime_env/pyproject.toml pins
# (SimpleITK 2.3.1, lifelines 0.27.8, pandas 2.2.2, NumPy 1.26.4, scikit-learn 1.4.2,
# SciPy 1.11.4) and what lifelines pulls in, scikit-survival 0.23.1 (16 of v1.1's 34
# configurations imported it; 0.23 is the series that works with scikit-learn 1.4),
# Matplotlib (13 imported it for alignment checks) and PyRadiomics' dependencies, all as
# wheels for Python 3.12; six 1.17.0 and Pillow 11.3.0 came with base 0.1.1, 0.1.3 lacks them.
# setuptools, wheel and versioneer only build PyRadiomics below.
RUN python -m pip install --no-cache-dir \
        numpy==1.26.4 scipy==1.11.4 pandas==2.2.2 scikit-learn==1.4.2 SimpleITK==2.3.1 \
        lifelines==0.27.8 autograd==1.9.1 autograd-gamma==0.5.0 formulaic==1.2.2 \
        interface_meta==2.0.1 narwhals==2.29.0 wrapt==2.5.2 typing_extensions==4.16.0 \
        scikit-survival==0.23.1 ecos==2.0.14 osqp==1.1.3 numexpr==2.14.2 joblib==1.6.0 \
        threadpoolctl==3.8.0 cloudpickle==3.1.3 Jinja2==3.1.6 MarkupSafe==3.0.4 \
        matplotlib==3.10.9 contourpy==1.3.3 cycler==0.12.1 fonttools==4.68.0 kiwisolver==1.5.1 \
        pillow==11.3.0 \
        packaging==26.3 pyparsing==3.3.3 python-dateutil==4.0.0 pytz==2026.6 tzdata==2026.6 \
        PyWavelets==1.10.0 pykwalify==1.8.0 docopt==0.6.2 ruamel.yaml==0.19.1 six==1.17.0 \
        setuptools==84.2.1 wheel==0.48.0 versioneer==0.29

# PyRadiomics 3.1.0 from its GitHub release commit (tag v3.1.0, 6a761c4e), built here against
# NumPy 1.26.4: PyPI's 3.1.0 has wheels only for Python 3.7-3.9 and its sdist lacks a C
# header, so every v1.1 run spent 1-22 minutes installing it. The base image's gcc builds the
# C extensions (the standalone Python names clang). The release commit says 3.0.1a1 in
# pyproject.toml and versioneer derives 3.1.0a2.post8 from the repository's other tags, so
# the build commits the version as 3.1.0 and tags it alone: pip and radiomics.__version__
# then both report 3.1.0.
RUN git clone --quiet https://github.com/AIM-Harvard/pyradiomics /tmp/pyradiomics \
    && cd /tmp/pyradiomics \
    && git checkout --quiet 6a761c4eb01905cfcb1139b0b158547c55edd4df \
    && sed -i 's/^version = "3.0.1a1"$/version = "3.1.0"/' pyproject.toml \
    && git -c user.name=build -c user.email=build@localhost commit --quiet -am "version 3.1.0" \
    && git tag -l | xargs git tag -d > /dev/null && git tag 3.1.0 \
    && CC=gcc python -m pip install --no-cache-dir --no-build-isolation --no-deps . \
    && cd / && rm -rf /tmp/pyradiomics \
    && python -m pip uninstall -y versioneer wheel \
    && python -c "import radiomics; assert radiomics.__version__ == '3.1.0', radiomics.__version__"

# The v1.1 task directory: the CTs and GTV-1 masks of the v1.1 release less LUNG1-246, whose
# mask lies 342 mm outside its CT (assets), and this rebuild's 210/210 split of the other 420
# patients (overrides: train_clinical.csv, prediction_ids.csv, split.json). The held-out
# outcomes stay with the verifier. v1.1's runtime_env/ described a uv environment that needs
# the network and is left out; the stack above replaces it.
ARG BASE=/media/user/data/agenthle/health_medicine/nsclc_radiomics_cox_signature_v1/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
COPY radiomic_model.py /opt/radiomic_model.py
RUN chmod 644 /opt/radiomic_model.py
RUN install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/health_medicine \
        /media/user/data/agenthle/health_medicine/nsclc_radiomics_cox_signature_v1 ${BASE}

# One extraction and model fit as a build check. Its HOME is a scratch directory, so that
# Matplotlib's caches are not left in the agent's home owned by root.
COPY smoke_test.py /tmp/smoke_test.py
RUN HOME=/tmp/smoke-home python /tmp/smoke_test.py ${BASE} && rm -rf /tmp/smoke_test.py /tmp/smoke-home

# PyRadiomics' command-line tool, which pip put beside python in /opt/python/bin, on the agent's
# PATH too: the instruction's settings fit its --param file as well as the Python API.
RUN ln -s /opt/python/bin/pyradiomics /usr/local/bin/pyradiomics && pyradiomics --version
