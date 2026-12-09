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
# (this Task's runtime is mjlab's uv project, which needs Python 3.11, so it cannot go into the
# system Python; v1.1's VM had these in its system Python too)
RUN python -m pip install --no-cache-dir \
        numpy==2.5.4 scipy==1.18.1 pandas==3.1.1 matplotlib==3.11.2 openpyxl==3.1.5 pyyaml==6.0.3
# ---- end of the standard Python packages ----

# ffmpeg and ffprobe, which mediapy runs to write the playback videos (the base already has
# Mesa's EGL and GL drivers for offscreen MuJoCo rendering), libOpenGL, without which the dev
# group's pymeshlab cannot load its plugins, and jsonschema in the system Python to check the
# report against input/output_schema.json; v1.1's VM had all of them.
RUN apt-get update \
    && apt-get install -y --no-install-recommends ffmpeg=7:4.4.2-0ubuntu0.22.04.1 \
        libopengl0=1.4.0-1 \
    && rm -rf /var/lib/apt/lists/* \
    && python -m pip install --no-cache-dir \
        jsonschema==4.25.1 jsonschema-specifications==2025.9.1 referencing==0.37.0 \
        rpds-py==0.27.1 attrs==25.4.0 typing-extensions==4.15.0 \
    && ln -s /opt/python/bin/jsonschema /usr/local/bin/jsonschema

# The mjlab project pins Python 3.11 and is meant to be set up with uv (input/task_brief.md), so
# this Task has uv 0.11.3 (v1.1's VM had it) with a uv-managed CPython 3.11.15, and a complete
# uv cache: every wheel the bundled uv.lock resolves to for the CPU extra, its dev dependency
# group (which `uv run` installs by default), the uv_build backend that builds mjlab itself, and
# jsonschema for `uv run --with jsonschema` (21 of v1.1's configurations imported it).
# The cache is kept read-only (root-owned) in /opt/uv/cache-pristine. uv cannot use a read-only
# cache (it opens lock files there for writing), so the cache uv uses, /opt/uv/cache, is hard
# links to the same files in directories the agent owns: uv adds its own entries there, and the
# wheels themselves stay read-only. With UV_OFFLINE and no Python downloads, `uv sync` and
# `uv run` work as the instruction runs them, without the network.
ARG UV_VERSION=0.11.3
ARG UV_SHA256=c0f3236f146e55472663cfbcc9be3042a9f1092275bbe3fe2a56a6cbfd3da5ce
ARG BASE=/media/user/data/agenthle/engineering/humanoid_wbc_policy_evaluation/base
ENV UV_PYTHON_INSTALL_DIR=/opt/uv/python \
    UV_LINK_MODE=copy
COPY --chown=root:root assets/base/input/runtime_env/mjlab.zip /tmp/mjlab.zip
RUN export HOME=/root UV_CACHE_DIR=/opt/uv/cache-pristine \
    && curl -fsSL --retry 5 -o /tmp/uv.tar.gz \
        "https://github.com/astral-sh/uv/releases/download/${UV_VERSION}/uv-x86_64-unknown-linux-gnu.tar.gz" \
    && echo "${UV_SHA256}  /tmp/uv.tar.gz" | sha256sum -c - \
    && tar xzf /tmp/uv.tar.gz -C /tmp \
    && install -m 0755 /tmp/uv-x86_64-unknown-linux-gnu/uv /tmp/uv-x86_64-unknown-linux-gnu/uvx /usr/local/bin/ \
    && rm -rf /tmp/uv.tar.gz /tmp/uv-x86_64-unknown-linux-gnu \
    && uv python install --no-bin 3.11.15 \
    && mkdir /tmp/prime && cd /tmp/prime && unzip -q /tmp/mjlab.zip && cd "mjlab (Copy)" \
    && uv sync --python 3.11 --extra cpu --locked \
    && uv run --python 3.11 --extra cpu --with jsonschema python -c "import jsonschema" \
    && rm -rf .venv && uv sync --python 3.11 --extra cpu --no-dev --locked \
    && cd / && rm -rf /tmp/prime /tmp/mjlab.zip /root/.cache \
    && chown -R root:root /opt/uv && chmod -R u+rwX,go+rX,go-w /opt/uv \
    && cp -al /opt/uv/cache-pristine /opt/uv/cache \
    && find /opt/uv/cache -type f \( -name .lock -o -name .git \) -delete \
    && find /opt/uv/cache -type d -exec chown user:user {} +
ENV UV_CACHE_DIR=/opt/uv/cache \
    UV_OFFLINE=1 \
    UV_PYTHON_DOWNLOADS=never \
    MUJOCO_GL=egl \
    PYOPENGL_PLATFORM=egl \
    OMP_NUM_THREADS=4 \
    MKL_NUM_THREADS=4 \
    OPENBLAS_NUM_THREADS=4

# The v1.1 task directory: input/ from the v1.1 data release (assets/), with this rebuild's
# policy_cases.json (every command carries --seed), task_brief.md and output_schema.json
# (overrides/), and the bundled play.py patched to take --seed and then fix PyTorch at 4 threads
# (play-seed.patch), owned by the agent, directories 0755, files 0644. Every input file and
# directory gets one modification time, so the time stamps do not tell which inputs this rebuild
# changed. v1.1's reference.7z is left out.
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
COPY play-seed.patch /tmp/play-seed.patch
RUN mkdir /tmp/patch && cd /tmp/patch \
    && unzip -q ${BASE}/input/runtime_env/mjlab.zip 'mjlab (Copy)/src/mjlab/scripts/play.py' \
    && patch -d "mjlab (Copy)" -p1 < /tmp/play-seed.patch \
    && zip -q ${BASE}/input/runtime_env/mjlab.zip 'mjlab (Copy)/src/mjlab/scripts/play.py' \
    && cd / && rm -rf /tmp/patch /tmp/play-seed.patch \
    && chmod -R u=rwX,go=rX ${BASE} \
    && chown -R user:user ${BASE} \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/engineering \
        /media/user/data/agenthle/engineering/humanoid_wbc_policy_evaluation \
    && find ${BASE}/input -exec touch -h -d @1777593600 {} +

# Smoke test as the agent, with a scratch HOME and no network: the instruction's `uv sync`, then
# case 02's video_command exactly as policy_cases.json gives it (uv run also installs the dev
# group from the cache), which must write a 270-frame 1280x720 video through EGL, and
# `uv run --with jsonschema`.
COPY smoke_test.sh /tmp/smoke_test.sh
RUN --network=none su user -s /bin/bash -c "HOME=/tmp/smoke-home bash /tmp/smoke_test.sh ${BASE}" \
    && rm -rf /tmp/smoke_test.sh /tmp/smoke-home
