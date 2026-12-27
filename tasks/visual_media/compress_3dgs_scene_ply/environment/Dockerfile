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

RUN python -m pip install --no-cache-dir \
        numpy==2.5.4 scipy==1.18.1 pandas==3.1.1 matplotlib==3.11.2 openpyxl==3.1.5 pyyaml==6.0.3

# The 3DGS runtime v1.1's runs printed (torch 2.7.0+cu128, torchvision 0.22.0+cu128, Pillow
# 12.2.0, plyfile 1.1.4, tqdm 4.67.3), plus the lpips package, which six v1.1 runs tried to
# import and one installed over the network; setuptools and wheel build the extensions below.
RUN python -m pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cu128 \
        torch==2.7.0+cu128 torchvision==0.22.0+cu128 \
    && python -m pip install --no-cache-dir \
        pillow==12.2.0 plyfile==1.1.4 tqdm==4.67.3 lpips==0.1.4 setuptools==80.9.0 wheel==0.45.1

# Numerical libraries use the 8 CPUs the Task declares, not the Host's cores that
# os.cpu_count() reports. TORCH_HOME holds the LPIPS weights below.
ENV OMP_NUM_THREADS=8 MKL_NUM_THREADS=8 OPENBLAS_NUM_THREADS=8 TORCH_HOME=/opt/torch-home

# The official runtime: graphdeco-inria/gaussian-splatting 472689c with its pinned submodules
# diff-gaussian-rasterization 59f5f77 (and its glm) and simple-knn 44f7642, at
# /opt/gaussian-splatting, root-owned. The two CUDA extensions are compiled with CUDA 12.8's nvcc
# (torch's CUDA) for every architecture torch 2.7.0+cu128 supports, sm_75 to sm_120 plus PTX
# (v1.1's were built for sm_89 only and failed on an A10 with "no kernel image"), and installed
# into the system Python with Ubuntu's GCC 11 (the base Python's sysconfig names clang); the toolkit
# is removed again in the same step. simple-knn needs
# `#include <cfloat>` to compile with CUDA 12.8 (FLT_MAX). SIBR_viewers is not checked out.
RUN git clone --quiet https://github.com/graphdeco-inria/gaussian-splatting.git /opt/gaussian-splatting \
    && cd /opt/gaussian-splatting \
    && git checkout --quiet 472689c0dc70417448fb451bf529ae532d32c095 \
    && git submodule update --init --recursive --quiet submodules/diff-gaussian-rasterization submodules/simple-knn \
    && test "$(git -C submodules/diff-gaussian-rasterization rev-parse HEAD)" = 59f5f77e3ddbac3ed9db93ec2cfe99ed6c5d121d \
    && test "$(git -C submodules/simple-knn rev-parse HEAD)" = 44f764299fa305faf6ec5ebd99939e0508331503 \
    && sed -i 's|^#include <vector>$|#include <vector>\n#include <cfloat>|' submodules/simple-knn/simple_knn.cu \
    && grep -q '^#include <cfloat>$' submodules/simple-knn/simple_knn.cu \
    && curl -fsSL --retry 5 -o /tmp/cuda-keyring.deb \
        https://developer.download.nvidia.com/compute/cuda/repos/ubuntu2204/x86_64/cuda-keyring_1.1-1_all.deb \
    && dpkg -i /tmp/cuda-keyring.deb && rm /tmp/cuda-keyring.deb \
    && apt-get update \
    && apt-get install -y --no-install-recommends cuda-nvcc-12-8 cuda-cudart-dev-12-8 cuda-cccl-12-8 cuda-cuobjdump-12-8 \
    && python -m pip install --no-cache-dir ninja==1.11.1.4 \
    && CC=gcc CXX=g++ CUDA_HOME=/usr/local/cuda-12.8 TORCH_CUDA_ARCH_LIST="7.5;8.0;8.6;8.9;9.0;10.0;12.0+PTX" MAX_JOBS=8 \
        python -m pip install --no-cache-dir --no-build-isolation \
            ./submodules/diff-gaussian-rasterization ./submodules/simple-knn \
    && for so in /opt/python/lib/python3.12/site-packages/diff_gaussian_rasterization/_C*.so \
            /opt/python/lib/python3.12/site-packages/simple_knn/_C*.so; do \
        archs=$(/usr/local/cuda-12.8/bin/cuobjdump --list-elf "$so" | grep -o 'sm_[0-9]*' | sort -u | tr '\n' ' '); \
        echo "$so: $archs"; \
        test "$archs" = "sm_100 sm_120 sm_75 sm_80 sm_86 sm_89 sm_90 "; \
        /usr/local/cuda-12.8/bin/cuobjdump --list-ptx "$so" | grep -q 'sm_120'; done \
    && python -m pip uninstall -y ninja \
    && apt-get purge -y --auto-remove cuda-nvcc-12-8 cuda-cudart-dev-12-8 cuda-cccl-12-8 cuda-cuobjdump-12-8 cuda-keyring \
    && rm -rf /var/lib/apt/lists/* /usr/local/cuda-12.8 /usr/local/cuda /etc/apt/sources.list.d/cuda* \
        submodules/diff-gaussian-rasterization/build submodules/simple-knn/build \
        submodules/*/*.egg-info \
    && chown -R root:root /opt/gaussian-splatting /usr/local

# LPIPS weights for the bundled lpipsPyTorch and the lpips package, which download them on first
# use (26 of v1.1's runs did; offline this failed): the torchvision VGG16, AlexNet and
# SqueezeNet 1.1 backbones and lpipsPyTorch's linear layers v0.1, checked by SHA-256.
RUN install -d /opt/torch-home/hub/checkpoints && cd /opt/torch-home/hub/checkpoints \
    && for f in vgg16-397923af.pth alexnet-owt-7be5be79.pth squeezenet1_1-b8a52dc0.pth; do \
        curl -fsSL --retry 5 -o "$f" "https://download.pytorch.org/models/$f"; done \
    && for n in vgg alex squeeze; do \
        curl -fsSL --retry 5 -o "$n.pth" \
            "https://raw.githubusercontent.com/richzhang/PerceptualSimilarity/master/lpips/weights/v0.1/$n.pth"; done \
    && printf '%s  %s\n' \
        397923af8e79cdbb6a7127f12361acd7a2f83e06b05044ddf496e83de57a5bf0 vgg16-397923af.pth \
        7be5be791159472b1fbf3c69796f7cb30dca7ad8466c2df70058c37116cdee02 alexnet-owt-7be5be79.pth \
        b8a52dc049b60e4b6ab68ad0df457362afab8b6304b2febdc1650a5dab4d7e7b squeezenet1_1-b8a52dc0.pth \
        a78928a0af1e5f0fcb1f3b9e8f8c3a2a5a3de244d830ad5c1feddc79b8432868 vgg.pth \
        df73285e35b22355a2df87cdb6b70b343713b667eddbda73e1977e0c860835c0 alex.pth \
        4a5350f23600cb79923ce65bb07cbf57dca461329894153e05a1346bd531cf76 squeeze.pth \
        | sha256sum -c - \
    && chmod 0644 *.pth && chown -R root:root /opt/torch-home

# The v1.1 task directory: input/ from the v1.1 data release (environment/assets) with this
# rebuild's three edited inputs (overrides/input: task_prompt.md, baseline_results.json and
# scene_manifest.json, whose baseline is now the grader's protocol), software/ with Linux entry
# points instead of v1.1's .bat wrappers (overrides/software), and an empty output/. The COLMAP
# points are converted to sparse/0/points3D.ply here, by the official loader's own functions, as
# its first load would otherwise do inside input/. Owned by the agent, directories 0755, files
# 0644, the two entry points 0755, and every path one timestamp (2026-10-27 00:00 UTC, the source
# snapshot), so the edited inputs do not stand out by date.
ARG BASE=/media/user/data/agenthle/visual_media/compress_3dgs_scene_ply/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN cd ${BASE}/input/scene/sparse/0 \
    && PYTHONPATH=/opt/gaussian-splatting PYTHONDONTWRITEBYTECODE=1 python -c \
        "from scene.dataset_readers import read_points3D_binary, storePly; \
        xyz, rgb, _ = read_points3D_binary('points3D.bin'); storePly('points3D.ply', xyz, rgb); \
        print(len(xyz), 'COLMAP points')" \
    && chown user:user points3D.ply \
    && chmod -R u=rwX,go=rX ${BASE} \
    && chmod 0755 ${BASE}/software/python_3dgs.sh ${BASE}/software/render_3dgs.sh \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/visual_media \
        /media/user/data/agenthle/visual_media/compress_3dgs_scene_ply ${BASE} \
    && find ${BASE} -exec touch -h -d @1793059200 {} +

# Build check, offline and as the agent with a scratch HOME (smoke_test.sh). There is no GPU at
# build time; the reference solution's case renders on the GPU as the agent.
COPY --chmod=0755 smoke_test.sh /tmp/smoke_test.sh
RUN --network=none install -d -o user -g user /tmp/smoke-home \
    && su user -s /bin/bash -c "HOME=/tmp/smoke-home /tmp/smoke_test.sh ${BASE}" \
    && rm -rf /tmp/smoke_test.sh /tmp/smoke-home \
    && test -z "$(find /home/user ! -user user)"
