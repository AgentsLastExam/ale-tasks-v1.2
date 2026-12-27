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

# The Task's software in the same Python: CPU-only PyTorch 2.11.0, the build v1.1's VM had, and
# diffusers 0.35.1, the release input/run_sample.sh pins (a later one could ship this very fix),
# with huggingface_hub, safetensors, Pillow and tqdm, which diffusers and input/sample.py import,
# every dependency pinned. v1.1's VM had no diffusers, and 25 of its 34 runs installed it from PyPI.
# No transformers, accelerate or DiT weights: the pipeline needs none of them. The console scripts
# go on the agent's PATH. tests/Dockerfile has the same lines, so the verifier runs the agent's
# file in this same Python.
RUN python -m pip install --no-cache-dir --no-deps --index-url https://download.pytorch.org/whl/cpu \
        torch==2.11.0+cpu \
    && python -m pip install --no-cache-dir \
        filelock==4.2.4 typing-extensions==4.16.0 sympy==1.14.0 mpmath==1.3.0 networkx==3.7 \
        jinja2==3.1.6 markupsafe==3.0.3 fsspec==2026.9.0 setuptools==78.1.0 \
        diffusers==0.35.1 huggingface-hub==0.36.2 hf-xet==1.8.0 safetensors==0.8.0 pillow==12.2.0 \
        tqdm==4.67.3 importlib-metadata==10.2.0 zipp==4.1.2 regex==2026.11.19 requests==2.34.2 \
        certifi==2026.11.20 charset-normalizer==3.5.2 idna==3.20 urllib3==2.8.0 \
    && python -m pip check \
    && for tool in torchrun diffusers-cli hf huggingface-cli tqdm; do \
           ln -s /opt/python/bin/$tool /usr/local/bin/$tool; done

# Numerical libraries use the 4 CPUs the Task declares, not the host's cores.
ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4

# The v1.1 task directory, owned by the agent: input/ from the v1.1 data release, unchanged
# (directories 0755, files 0644), and an empty output/. v1.1's software/README.md (a note that no
# launcher is needed) and reference.7z are left out.
ARG BASE=/media/user/data/agenthle/computing_math/dit_pipeline_cfg_alignment_fid_256_001/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
RUN chmod -R u=rwX,go=rX ${BASE} \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/computing_math \
        /media/user/data/agenthle/computing_math/dit_pipeline_cfg_alignment_fid_256_001 ${BASE}

# Smoke test as the agent, from a scratch directory and HOME:
# the one Python with PyTorch 2.11.0 and diffusers 0.35.1, a 3-step DDIM and DDPM sample with
# Diffusers' own DiTPipeline on tiny random models, the task files readable and output/ writable.
COPY smoke_test.py /tmp/smoke_test.py
RUN cd /tmp && runuser -u user -- env HOME=/tmp/smoke-home python3 /tmp/smoke_test.py ${BASE} \
    && rm -rf /tmp/smoke_test.py /tmp/smoke-home \
    && test -z "$(find /home/user ! -user user)"
