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

# The Task's runtime in the system Python: v1.1's input/runtime_env/uv.lock, its Python >= 3.12
# branch (NumPy 2.2.6, SciPy 1.17.1, pandas 2.2.3, scikit-image 0.25.2, tifffile 2025.5.10 and the
# rest of the lock), which v1.1's wrapper built with uv over the network inside output/; and
# Matplotlib, which v1.1 runs used for previews.
RUN python -m pip install --no-cache-dir \
        numpy==2.2.6 scipy==1.17.1 pandas==2.2.3 scikit-image==0.25.2 tifffile==2025.5.10 \
        pillow==12.2.0 imageio==2.37.3 networkx==3.6.1 lazy-loader==0.5 packaging==26.1 \
        python-dateutil==2.9.0.post0 pytz==2026.1.post1 six==1.17.0 tzdata==2026.1 \
        matplotlib==3.10.8 contourpy==1.3.3 cycler==0.12.1 fonttools==4.62.1 kiwisolver==1.5.0 \
        pyparsing==3.3.2

# CellProfiler 4.2.8, headless, in its own Python 3.10 environment at /opt/cellprofiler-4.2.8, as
# v1.1's machine had it: Ubuntu's Python 3.10, OpenJDK 11 for its Java bridge (Bio-Formats), and
# the dependency versions of v1.1's installation, every one pinned with its PyPI hash. Four have
# no Python 3.10 wheel and are built from source here, so the compilers and headers come in for
# the build and go out after it. wxPython, the GUI toolkit, is left out. `cellprofiler` on PATH
# runs this installation; its Python (/opt/cellprofiler-4.2.8/bin/python) imports cellprofiler and
# cellprofiler_core. No pipeline is staged: v1.1 runs that downloaded the tutorial's pipeline
# reproduced the reference tables exactly.
ENV JAVA_HOME=/usr/lib/jvm/java-11-openjdk-amd64
COPY cellprofiler-build-requirements.txt cellprofiler-requirements.txt cellprofiler-sdist-requirements.txt /tmp/
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        python3.10-venv libpython3.10 openjdk-11-jdk-headless libmysqlclient21 libgomp1 \
        python3.10-dev build-essential gfortran pkg-config default-libmysqlclient-dev \
        libopenblas-dev liblapack-dev \
    && echo "$JAVA_HOME/lib/server" > /etc/ld.so.conf.d/cellprofiler-jvm.conf && ldconfig \
    && /usr/bin/python3.10 -m venv /opt/cellprofiler-4.2.8 \
    && /opt/cellprofiler-4.2.8/bin/python -m pip install --no-cache-dir --require-hashes \
        --no-deps -r /tmp/cellprofiler-build-requirements.txt \
    && /opt/cellprofiler-4.2.8/bin/python -m pip install --no-cache-dir --require-hashes --no-deps \
        --only-binary :all: -r /tmp/cellprofiler-requirements.txt \
    && /opt/cellprofiler-4.2.8/bin/python -m pip install --no-cache-dir --require-hashes --no-deps \
        --no-build-isolation -r /tmp/cellprofiler-sdist-requirements.txt \
    && { /opt/cellprofiler-4.2.8/bin/python -m pip check || true; } | tee /tmp/pip-check.txt \
    && ! grep -v -i -e "requires wxpython" -e "^No broken requirements" /tmp/pip-check.txt \
    && apt-get purge -y --auto-remove python3.10-dev build-essential gfortran pkg-config \
        default-libmysqlclient-dev libopenblas-dev liblapack-dev \
    && apt-get install -y --no-install-recommends libopenblas0 liblapack3 \
    && rm -rf /var/lib/apt/lists/* /tmp/cellprofiler-*requirements.txt /tmp/pip-check.txt /root/.cache \
    && ln -s /opt/cellprofiler-4.2.8/bin/cellprofiler /usr/local/bin/cellprofiler

# The v1.1 task directory: input/ from the v1.1 data release (the 52 TIFFs and the dose metadata),
# with this rebuild's task_instructions.md (overrides/), and an empty output/, all owned by the
# agent. v1.1's runtime_env/ and software/ (the uv wrapper, which needed the network) and its
# encrypted reference archive are not staged.
ARG BASE=/media/user/data/agenthle/life_sciences/cell_translocation_analysis/base
# Create the parent directories of the COPY --chmod targets first: newer BuildKit (Docker 29)
# gives directories that COPY --chmod creates the file mode (0644, not enterable), older
# builders 0755 (AgentsLastExam/orbit#275); listing them makes both builders agree.
RUN install -d -m 0755 -o user -g user /media/user /media/user/data /media/user/data/agenthle \
    /media/user/data/agenthle/life_sciences \
    /media/user/data/agenthle/life_sciences/cell_translocation_analysis
COPY --chown=user:user --chmod=0644 assets/base/input/ ${BASE}/input/
COPY --chown=user:user --chmod=0644 overrides/ ${BASE}/
RUN find ${BASE} -type d -exec chmod 0755 {} + \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/life_sciences \
        /media/user/data/agenthle/life_sciences/cell_translocation_analysis ${BASE}

# Smoke test, as the agent: both Pythons import their stacks at the pinned versions, and
# `cellprofiler -c -r` runs a small headless pipeline on two of the Task's images.
COPY smoke_test.sh smoke_pipeline.py /tmp/smoke/
RUN chmod -R a+rX /tmp/smoke \
    && su user -s /bin/bash -c "bash /tmp/smoke/smoke_test.sh ${BASE}" \
    && rm -rf /tmp/smoke
