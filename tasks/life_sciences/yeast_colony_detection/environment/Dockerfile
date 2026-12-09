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

# ---- standard Python packages: identical wherever a Task brings no runtime of its own ----
RUN python -m pip install --no-cache-dir \
        numpy==2.5.4 scipy==1.18.1 pandas==3.1.1 matplotlib==3.11.2 openpyxl==3.1.5 pyyaml==6.0.3
# ---- end of the standard Python packages ----

# Image analysis in the agent's Python: scikit-image and scikit-learn, which v1.1's system Python
# had (its runs print skimage 0.25.2 and sklearn 1.7.2), and a Pillow with Image.Resampling
# (v1.1's 9.0.1 lacked it, which broke four runs). ImageMagick's identify and convert, which three
# v1.1 runs used to inspect the photo.
RUN python -m pip install --no-cache-dir \
        scikit-image==0.26.0 scikit-learn==1.9.1 pillow==13.0.0 \
    && apt-get update \
    && apt-get install -y --no-install-recommends imagemagick \
    && rm -rf /var/lib/apt/lists/*

# CellProfiler 4.2.8, headless, in its own Python 3.10 environment at /opt/cellprofiler-4.2.8, as
# in v1.1: Ubuntu's Python 3.10, OpenJDK 11 for its Java bridge (Bio-Formats), and the dependency
# versions v1.1's installation had. Four of them are source releases built here (no Python 3.10
# wheels exist), so the compilers and headers come in for the build and go out after it.
# `cellprofiler` on PATH and the Task's software/cellprofiler both run this installation; its
# Python (/opt/cellprofiler-4.2.8/bin/python) imports cellprofiler_core, as v1.1 runs did.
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

# The v1.1 task directory: the photo and the mask (input/), the CellProfiler entry point
# (software/cellprofiler, executable here; v1.1 shipped it as 0644) and an empty output/, all
# owned by the agent. v1.1's encrypted reference archive is not staged.
ARG BASE=/media/user/data/agenthle/life_sciences/yeast_colony_detection/base
# Create the parent directories of the COPY --chmod targets first: newer BuildKit (Docker 29)
# gives directories that COPY --chmod creates the file mode (0644, not enterable), older
# builders 0755 (AgentsLastExam/orbit#275); listing them makes both builders agree.
RUN install -d -m 0755 -o user -g user /media/user /media/user/data /media/user/data/agenthle \
    /media/user/data/agenthle/life_sciences \
    /media/user/data/agenthle/life_sciences/yeast_colony_detection ${BASE}
COPY --chown=user:user --chmod=0644 assets/base/input/ ${BASE}/input/
COPY --chown=user:user --chmod=0755 assets/base/software/cellprofiler ${BASE}/software/cellprofiler
RUN chmod 0755 ${BASE}/input ${BASE}/software \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/life_sciences \
        /media/user/data/agenthle/life_sciences/yeast_colony_detection ${BASE}

# Smoke test, as the agent with the network unused: both Pythons import their stacks, and
# CellProfiler runs a small headless pipeline (smoke_test.sh) on the Task's own photo.
COPY smoke_test.sh smoke_pipeline.py /tmp/smoke/
RUN chmod -R a+rX /tmp/smoke \
    && su user -s /bin/bash -c "bash /tmp/smoke/smoke_test.sh ${BASE}" \
    && rm -rf /tmp/smoke
