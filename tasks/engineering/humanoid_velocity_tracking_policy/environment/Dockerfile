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

# What Isaac Sim and Isaac Lab need from the system: the Vulkan loader and GLU (a GPU Sandbox
# mounts the NVIDIA driver and its Vulkan ICD, not the loader), and cmake, which isaaclab.sh
# --install requires (build-essential is in the base).
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libvulkan1=1.3.204.1-2 libglu1-mesa=9.0.2-1 cmake=3.22.1-1ubuntu1.22.04.2 \
    && rm -rf /var/lib/apt/lists/*

# Isaac Sim's EULA and privacy consent are accepted (one v1.1 run stopped at the prompt), and
# numerical libraries use the 16 CPUs the Task declares, not the Host's cores that
# os.cpu_count() reports.
ENV ACCEPT_EULA=Y PRIVACY_CONSENT=Y OMNI_KIT_ACCEPT_EULA=YES \
    OMP_NUM_THREADS=16 MKL_NUM_THREADS=16 OPENBLAS_NUM_THREADS=16

# Isaac Sim 5.1.0 needs CPython 3.11: python-build-standalone's 3.11.13 (the patch release of the
# NGC Isaac Lab 2.3.2 image; v1.1's venv had 3.11.9) at /opt/isaac-python, root-owned. Every pip
# step below is held to constraints.txt: the versions of NVIDIA's Isaac Lab 2.3.2 container
# (nvcr.io/nvidia/isaac-lab:2.3.2, which the audit ran), with Isaac Sim's own exact pins where they
# differ (MarkupSafe 2.1.3) and the pip-only Isaac Sim packages, because Isaac Lab's requirements
# are unpinned and resolve today to tensordict, stable-baselines3 and skrl releases that need a
# newer PyTorch than Isaac Sim's 2.7.0; setuptools 78.1.1 keeps pkg_resources, which building
# flatdict (an Isaac Lab dependency) needs. Only starlette is left out: Isaac Sim's fastapi takes
# 0.45.3 and Isaac Lab then pins 0.49.1, as in that container.
COPY constraints.txt /opt/isaac-python/constraints.txt
ARG PIP_CONSTRAINT=/opt/isaac-python/constraints.txt
RUN curl -fsSL --retry 5 -o /tmp/python.tar.gz \
        "https://github.com/astral-sh/python-build-standalone/releases/download/20250818/cpython-3.11.13%2B20250818-x86_64-unknown-linux-gnu-install_only.tar.gz" \
    && echo "b3d07471abdf1b3d2867dd44f095c891fb072bab5667b9322355546f9f9c5dda  /tmp/python.tar.gz" | sha256sum -c - \
    && tar xzf /tmp/python.tar.gz -C /opt/isaac-python --strip-components=1 \
    && rm /tmp/python.tar.gz \
    && /opt/isaac-python/bin/python3.11 -m pip install --no-cache-dir setuptools==78.1.1 \
    && /opt/isaac-python/bin/python3.11 -m pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cu128 \
        torch==2.7.0+cu128 torchvision==0.22.0+cu128 torchaudio==2.7.0+cu128

# Isaac Sim 5.1.0 from NVIDIA's pip index, every package and the extension cache, as Isaac Lab's
# pip installation guide does (v1.1's venv had isaacsim 5.1.0.0 with its extscache packages).
RUN /opt/isaac-python/bin/python3.11 -m pip install --no-cache-dir \
        --extra-index-url https://pypi.nvidia.com "isaacsim[all,extscache]==5.1.0"

# Isaac Lab 2.3.2 (tag v2.3.2, commit 37ddf62) at /opt/IsaacLab, installed with its own
# isaaclab.sh --install into that Python: the six source packages editable, and the RL
# libraries it installs (rsl-rl-lib 3.1.2, skrl 1.4.3, stable-baselines3 2.7.1, rl_games 1.6.1,
# robomimic). v1.1's venv lacked rsl-rl-lib and 7 of its runs failed to import it; the others are
# the NGC image's. `python`, `python3`, `pip` and `pip3` are this Python (isaaclab.sh finds it
# through `python`). isaaclab.sh starts with `tabs 4`, which fails and ends the script in a
# shell whose TERM is unset or dumb, as an agent's often is, so that line may now fail.
RUN git clone --depth 1 --branch v2.3.2 https://github.com/isaac-sim/IsaacLab.git /opt/IsaacLab \
    && test "$(git -C /opt/IsaacLab rev-parse HEAD)" = 37ddf626871758333d6ed89cf64ad702aef127d0 \
    && sed -i 's/^tabs 4$/tabs 4 2>\/dev\/null || true/' /opt/IsaacLab/isaaclab.sh \
    && grep -qx 'tabs 4 2>/dev/null || true' /opt/IsaacLab/isaaclab.sh \
    && ln -sf /opt/isaac-python/bin/python3.11 /usr/local/bin/python \
    && ln -sf /opt/isaac-python/bin/python3.11 /usr/local/bin/python3 \
    && ln -sf /opt/isaac-python/bin/pip3.11 /usr/local/bin/pip \
    && ln -sf /opt/isaac-python/bin/pip3.11 /usr/local/bin/pip3 \
    && cd /opt/IsaacLab \
    && TERM=xterm HOME=/root PIP_NO_CACHE_DIR=1 ./isaaclab.sh --install \
    && for p in isaaclab isaaclab_assets isaaclab_contrib isaaclab_mimic isaaclab_rl isaaclab_tasks \
            rsl-rl-lib skrl stable-baselines3 rl-games robomimic torch; do \
        python -m pip show "$p" > /dev/null || { echo "missing $p"; exit 1; }; done \
    && python -m pip freeze --all > /opt/isaac-python/pip-freeze.txt \
    && rm -rf /root/.cache /tmp/* \
    && find /opt/IsaacLab -name __pycache__ -prune -exec rm -rf {} +

# Offline: Isaac Lab 2.3.2 enables the URDF importer 2.4.31, which Isaac Sim 5.1.0 does not ship
# (it has 2.4.30; v1.1's VMs downloaded 2.4.31 from NVIDIA's extension registry on first
# launch), so it goes into Isaac Sim's extension cache. The registry build of 2.4.31 depends on
# omni.kit.pip_archive (for Pillow), which the pip install has no copy of (Pillow is a pip package
# there), so that one dependency line goes, as in Isaac Sim's own pip build of 2.4.30; without it
# the importer cannot be enabled offline. The nine files of NVIDIA's asset server
# that the evaluation and Isaac Lab's velocity configs load (ground grid, sky texture, terrain
# material, UI arrows) are mirrored in /opt/isaac-assets, which Isaac Lab's apps/*.kit and
# Isaac Sim's extension defaults now name as the asset root.
COPY isaac-assets.sha256 /tmp/isaac-assets.sha256
RUN site=/opt/isaac-python/lib/python3.11/site-packages/isaacsim \
    && urdf=$site/extscache/isaacsim.asset.importer.urdf-2.4.31+107.3.3.lx64.r.cp311 \
    && curl -fsSL --retry 5 -o /tmp/urdf.zip \
        "https://d4i3qtqj3r0z5.cloudfront.net/isaacsim.asset.importer.urdf-2.4.31%2B107.3.3.lx64.r.cp311.zip" \
    && echo "665cc13d48842ac6d0c203359819c1d5c767a1d920fb8a00179e147ec2fb5201  /tmp/urdf.zip" | sha256sum -c - \
    && mkdir "$urdf" && unzip -q /tmp/urdf.zip -d "$urdf" && rm /tmp/urdf.zip \
    && sed -i '/^"omni.kit.pip_archive" = {}/d' "$urdf/config/extension.toml" \
    && ! grep -q pip_archive "$urdf/config/extension.toml" \
    && server=https://omniverse-content-production.s3-us-west-2.amazonaws.com/Assets/Isaac/5.1 \
    && while read -r sum path; do \
        mkdir -p "/opt/isaac-assets/$(dirname "$path")" \
        && curl -fsSL --retry 5 -o "/opt/isaac-assets/$path" "$server/$path" \
        && echo "$sum  /opt/isaac-assets/$path" | sha256sum -c - || exit 1; \
    done < /tmp/isaac-assets.sha256 \
    && rm /tmp/isaac-assets.sha256 \
    && sed -i "s#$server#/opt/isaac-assets#g" /opt/IsaacLab/apps/*.kit /opt/IsaacLab/apps/isaacsim_4_5/*.kit \
    && grep -rl --include=extension.toml "$server" "$site" | xargs sed -i "s#$server#/opt/isaac-assets#g" \
    && ! grep -rq "$server" /opt/IsaacLab/apps "$site/exts" "$site/extscache" --include=*.kit --include=extension.toml \
    && chmod -R a+rX /opt/isaac-assets

# Isaac Sim's pip install keeps Kit's data, cache and logs inside the package (kit/data, kit/cache,
# kit/logs); they belong to the agent so that Kit runs as the agent. The Isaac Lab source tree
# belongs to the agent too, as v1.1's did, so it can add its own task configs there.
RUN kit=/opt/isaac-python/lib/python3.11/site-packages/isaacsim/kit \
    && install -d -o user -g user "$kit/data" "$kit/cache" "$kit/logs" \
    && chown -R user:user /opt/IsaacLab \
    && ln -s /opt/isaac-python/bin/tensorboard /usr/local/bin/tensorboard \
    && ln -s /opt/isaac-python/bin/isaacsim /usr/local/bin/isaacsim

# Isaac Sim's PhysX and CUDA interop open the driver by its development names, libcuda.so and
# libnvidia-ml.so, which some GPU hosts' driver mounts lack (only the .so.1 sonames): PhysX then
# runs on the CPU and an evaluation never ends. These links, in a directory of their own on the
# library path, point at the sonames the GPU Sandbox mounts.
RUN install -d /opt/isaac-python/cuda-link \
    && ln -s /usr/lib/x86_64-linux-gnu/libcuda.so.1 /opt/isaac-python/cuda-link/libcuda.so \
    && ln -s /usr/lib/x86_64-linux-gnu/libnvidia-ml.so.1 /opt/isaac-python/cuda-link/libnvidia-ml.so
ENV LD_LIBRARY_PATH=/opt/isaac-python/cuda-link

# The verifier runs on this image and runs the submitted policy as this account (tests/jail.py).
# Its uid and gid are a fixed 63417, used by no other Task: the kernel counts RLIMIT_NPROC, which
# the jail sets for the account, per uid across every container on a Host, so a system-assigned
# uid (999 and nearby) would share its count with other Tasks' accounts and could fail under load.
RUN groupadd --gid 63417 policyrunner \
    && useradd --uid 63417 --gid 63417 --no-create-home --home-dir /nonexistent \
        --shell /usr/sbin/nologin policyrunner

# The v1.1 task directory: input/ from the v1.1 data release, with the corrected SUCCESS.md and
# task_brief.md and the rewritten software/README.txt (overrides/), and an empty output/. Owned
# by the agent; directories 0755, files 0644; every entry gets one modification time (v1.1's
# snapshot date, 2026-10-27), since COPY keeps the source times and the rewritten files would
# otherwise stand out by date.
ARG BASE=/media/user/data/agenthle/engineering/humanoid_velocity_tracking_policy/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN printf '%s\n' \
        "b2287978073610b6cc62e4c74dd98ba46f939aedbc7ab604a8c7a407ccf07a7f  ${BASE}/input/eval/run_eval.py" \
        "8142f379b51e5998c2565a83cba3ded52e5c70ccadba69f0496e028eb06484f9  ${BASE}/input/eval/env_cfg.py" \
        "11f3192e61f2033916e123df35509ee2d55b1b839b93f07302a2fcdf7afaf798  ${BASE}/input/eval/metrics.py" \
        "7799e813508393569391405946d266350ab51eabdf2709a8967a4deef57bcdab  ${BASE}/input/eval/command_manager_cfg.py" \
        "c5c3e8ae8d7d39f8d7a19525b647b1d6eaaf37d918b293028aa046de080bb2b9  ${BASE}/input/assets/articulation_cfg.py" \
        "09b4098e86e1752762f8f0f2537674a6277d793bdc041dcd0149d923a477a6c1  ${BASE}/input/assets/robot.urdf" \
        | sha256sum -c - \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/engineering \
        /media/user/data/agenthle/engineering/humanoid_velocity_tracking_policy ${BASE} \
    && chmod 0755 /media/user /media/user/data /media/user/data/agenthle \
        /media/user/data/agenthle/engineering \
        /media/user/data/agenthle/engineering/humanoid_velocity_tracking_policy \
    && find ${BASE} -type d -exec chmod 0755 {} + \
    && find ${BASE} -type f -exec chmod 0644 {} + \
    && find ${BASE} -exec touch -h -d @1793059200 {} +

# Build check, offline, as the agent with a scratch HOME: versions, isaaclab.sh with TERM unset
# and dumb, run_eval.py --help, and Kit started headless from Isaac Lab's AppLauncher (there is
# no GPU at build time, so PhysX's GPU plugins report errors): the asset root is the mirror, the
# mirrored files resolve through it, and the URDF importer 2.4.31 converts input/assets/robot.urdf.
# A rollout and training need the GPU; the reference solution's case runs them offline.
COPY smoke_test.sh kit_smoke.py /tmp/
RUN --network=none smoke=$(mktemp -d) && chown user:user "$smoke" \
    && runuser -u user -- env HOME="$smoke" PYTHONDONTWRITEBYTECODE=1 bash /tmp/smoke_test.sh ${BASE} \
    && rm -rf "$smoke" /tmp/smoke_test.sh /tmp/kit_smoke.py /tmp/IsaacLab \
    && kit=/opt/isaac-python/lib/python3.11/site-packages/isaacsim/kit \
    && find "$kit/data" "$kit/cache" "$kit/logs" -mindepth 1 -delete \
    && test -z "$(find /home/user ! -user user)" \
    && test "$(find ${BASE} -printf '%T@\n' | sort -u)" = "1793059200.0000000000"
