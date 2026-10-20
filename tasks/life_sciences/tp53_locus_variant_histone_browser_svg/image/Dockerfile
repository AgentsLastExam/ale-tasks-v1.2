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

# The historical agent built pyBigWig during the run. Match the VM's zlib and
# curl development headers so that source installation and remote BigWig work.
RUN sed -i -e 's|http://archive.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20260918T000000Z/|g' \
           -e 's|http://security.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20260918T000000Z/|g' \
           /etc/apt/sources.list \
    && apt-get update -o Acquire::Check-Valid-Until=false \
    && apt-get install -y --no-install-recommends zlib1g-dev libcurl4-openssl-dev \
    && rm -rf /var/lib/apt/lists/*

COPY --chown=user:user assets/input/ /home/user/tp53_locus_variant_histone_browser_svg/base/input/
COPY --chown=user:user assets/software/ /home/user/tp53_locus_variant_histone_browser_svg/base/software/
ENV PATH="/opt/cua-server/.venv/bin:/home/user/.local/bin:${PATH}"
RUN chmod 0755 /usr/local/bin/uv /home/user/tp53_locus_variant_histone_browser_svg/base/software/open_ucsc_browser.sh \
    && ln -s /opt/google/chrome/google-chrome /usr/bin/google-chrome \
    && mkdir -p /home/user/tp53_locus_variant_histone_browser_svg/base/output \
      /media/user/data/agenthle/life_sciences/tp53_locus_variant_histone_browser_svg \
    && ln -s /home/user/tp53_locus_variant_histone_browser_svg/base \
      /media/user/data/agenthle/life_sciences/tp53_locus_variant_histone_browser_svg/base \
    && chown -R user:user /home/user/tp53_locus_variant_histone_browser_svg/base \
    && uv python install 3.14.3 \
    && uv venv --python 3.14.3 /opt/cua-server/.venv \
    && uv pip install --python /opt/cua-server/.venv/bin/python numpy==2.4.4 Pillow==12.2.0 \
    && chown -R user:user /opt/cua-server/.venv /home/user/.cache/uv /home/user/.local
