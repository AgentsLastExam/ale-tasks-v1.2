FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
RUN set -eu; \
    curl -fLsS --retry 3 --connect-timeout 20 https://github.com/astral-sh/uv/releases/download/0.11.3/uv-x86_64-unknown-linux-gnu.tar.gz -o /tmp/uv-release.tar.gz; \
    echo "c0f3236f146e55472663cfbcc9be3042a9f1092275bbe3fe2a56a6cbfd3da5ce  /tmp/uv-release.tar.gz" | sha256sum -c -; \
    tar -xzOf /tmp/uv-release.tar.gz uv-x86_64-unknown-linux-gnu/uv > /usr/local/bin/uv; \
    echo "fa5fc652fa5ed5b44fa8e7dda507f27975c02f59643787fd8ab4bf36f1ba7438  /usr/local/bin/uv" | sha256sum -c -; \
    chmod 0755 /usr/local/bin/uv; \
    rm /tmp/uv-release.tar.gz

RUN set -eu; \
    curl -fLsS --retry 3 --connect-timeout 20 https://mirror.cs.uchicago.edu/google-chrome/pool/main/g/google-chrome-stable/google-chrome-stable_130.0.6723.58-1_amd64.deb -o /tmp/chrome.deb; \
    echo "1d6142fbd3a9e236bf4b778fe7a37d8643a431b0ab6c5f8d1c473148b6fce478  /tmp/chrome.deb" | sha256sum -c -; \
    dpkg-deb --extract /tmp/chrome.deb /tmp/chrome-root; \
    mkdir -p /opt/google; \
    mv /tmp/chrome-root/opt/google/chrome /opt/google/chrome; \
    chmod 0755 /opt/google/chrome/chrome-sandbox; \
    rm -rf /tmp/chrome.deb /tmp/chrome-root

COPY --chown=user:user assets/input/ /home/user/ff5_public_reconstruction/base/input/
COPY --chown=user:user assets/software/ /home/user/ff5_public_reconstruction/base/software/
ENV PATH="/opt/cua-server/.venv/bin:/home/user/.local/bin:${PATH}"
RUN chmod 0755 /usr/local/bin/uv /home/user/ff5_public_reconstruction/base/software/* \
    && ln -s /opt/google/chrome/google-chrome /usr/bin/google-chrome \
    && mkdir -p /home/user/ff5_public_reconstruction/base/output \
    && chown -R user:user /home/user/ff5_public_reconstruction/base \
    && uv python install 3.14.3 \
    && uv venv --python 3.14.3 /opt/cua-server/.venv \
    && uv pip install --python /opt/cua-server/.venv/bin/python \
        numpy==2.4.4 pandas==3.0.2 requests==2.33.1 playwright==1.58.0 \
        greenlet==3.3.2 pyee==13.0.1 typing-extensions==4.15.0 \
        certifi==2026.2.25 charset-normalizer==3.4.7 idna==3.11 urllib3==2.6.3 \
        python-dateutil==2.9.0.post0 six==1.17.0 \
    && chown -R user:user /opt/cua-server/.venv /home/user/.cache/uv /home/user/.local

USER user
RUN UV_PROJECT_ENVIRONMENT=/tmp/ff5-build-env \
    uv sync --python /usr/bin/python3.10 --project /home/user/ff5_public_reconstruction/base/input/runtime_env --frozen \
    && rm -rf /tmp/ff5-build-env
USER root
