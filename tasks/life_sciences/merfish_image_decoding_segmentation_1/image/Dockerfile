FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
COPY assets/uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/merfish_image_decoding_segmentation_1/base/input/
COPY --chown=user:user assets/software/ /home/user/merfish_image_decoding_segmentation_1/base/software/
RUN --mount=type=bind,source=assets/python311.tar.gz,target=/tmp/ale-python311.tar.gz,readonly \
    mkdir -p /tmp/python-mirror/20260325 \
    && ln -s /tmp/ale-python311.tar.gz /tmp/python-mirror/20260325/cpython-3.11.15+20260325-x86_64-unknown-linux-gnu-install_only_stripped.tar.gz \
    && chmod +x /usr/local/bin/uv \
    && UV_CACHE_DIR=/tmp/python-uv-cache /usr/local/bin/uv python install \
      --no-bin --install-dir /home/user/.local/share/uv/python \
      --mirror file:///tmp/python-mirror 3.11.15 \
    && echo '8ade35c2e4123b4fb44dd3c7b00ff8f7cf980145b3035dee96761838209417f0  /home/user/.local/share/uv/python/cpython-3.11.15-linux-x86_64-gnu/bin/python3.11' | sha256sum -c - \
    && echo '7a71e7459abb2b8cb62b85d798089c353610b3f08124c53fac17e50892d9efe2  /home/user/.local/share/uv/python/cpython-3.11.15-linux-x86_64-gnu/lib/python3.11/_sysconfigdata__linux_x86_64-linux-gnu.py' | sha256sum -c - \
    && rm -rf /tmp/python-mirror /tmp/python-uv-cache \
    && mkdir -p /home/user/merfish_image_decoding_segmentation_1/base/output \
      /media/user/data/agenthle/life_sciences/merfish_image_decoding_segmentation_1 \
    && ln -s /home/user/merfish_image_decoding_segmentation_1/base \
      /media/user/data/agenthle/life_sciences/merfish_image_decoding_segmentation_1/base \
    && chmod +x /home/user/merfish_image_decoding_segmentation_1/base/software/merfish_runtime.sh \
    && chown -R user:user /home/user/merfish_image_decoding_segmentation_1 /home/user/.local/share/uv \
    && /usr/local/bin/uv --version \
    && /home/user/.local/share/uv/python/cpython-3.11.15-linux-x86_64-gnu/bin/python3.11 --version
