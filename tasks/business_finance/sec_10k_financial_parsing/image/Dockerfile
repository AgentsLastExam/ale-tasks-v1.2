FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0@sha256:d088f31d9e8eaecd1e14206e3115aae0eed0d19ede64281b3b9ca421e631309a
# These package hashes are verified against Ubuntu signed archive metadata.
# Reuse the exact base, dependency versions, and package contents without apt indexes.
RUN set -eu; \
    sed -i -e 's|http://archive.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20261009T000000Z/|g' -e 's|http://security.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20261009T000000Z/|g' /etc/apt/sources.list; \
    mkdir -p /tmp/ale-debs; \
    download() { \
      sha="$1"; path="$2"; file="/tmp/ale-debs/${path##*/}"; \
      for base in https://archive.ubuntu.com/ubuntu https://security.ubuntu.com/ubuntu https://snapshot.ubuntu.com/ubuntu/20261009T000000Z; do \
        if curl -fsSL --retry 2 --connect-timeout 15 "$base/$path" -o "$file" && printf '%s  %s\n' "$sha" "$file" | sha256sum -c -; then return 0; fi; \
      done; return 1; \
    }; \
    download 7cb48217cbd05e22248a801021410353b1e50d3cd6f864f907273c915ed78d2c pool/main/p/poppler/libpoppler118_22.02.0-2ubuntu0.14_amd64.deb; \
    download c7779f260e267b0008d5d8aecbf34b9a7a459203211b1da40c8cd3bd719876ca pool/main/p/poppler/libpoppler-glib8_22.02.0-2ubuntu0.14_amd64.deb; \
    download 5e2579fac5478529967f7955283676906f2692419117c5a49d2439ec5bea2498 pool/main/p/poppler/poppler-utils_22.02.0-2ubuntu0.14_amd64.deb; \
    download cd857d6b567e53cd929d2cab8fc99239e5807d37672ddc86e9a30a81d47ec1f3 pool/universe/r/rust-ripgrep/ripgrep_13.0.0-2ubuntu0.1_amd64.deb; \
    dpkg -i /tmp/ale-debs/libpoppler118*.deb /tmp/ale-debs/libpoppler-glib8*.deb /tmp/ale-debs/poppler-utils*.deb /tmp/ale-debs/ripgrep*.deb; \
    rm -rf /tmp/ale-debs

# Create the parent directories with their final owner before copying the corpus.
# Recursively chowning the copied files would duplicate the large corpus layer.
RUN mkdir -p /home/user/sec_10k_financial_parsing/base/input \
             /home/user/sec_10k_financial_parsing/base/software \
             /home/user/sec_10k_financial_parsing/base/output \
    && chown user:user /home/user/sec_10k_financial_parsing/base \
                       /home/user/sec_10k_financial_parsing/base/input \
                       /home/user/sec_10k_financial_parsing/base/software \
                       /home/user/sec_10k_financial_parsing/base/output

COPY assets/uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/sec_10k_financial_parsing/base/input/
COPY --chown=user:user assets/software/ /home/user/sec_10k_financial_parsing/base/software/
RUN chmod 0755 /usr/local/bin/uv /home/user/sec_10k_financial_parsing/base/software/python_with_task_deps.sh \
    && ln -s /usr/bin/python3.10 /usr/bin/python

USER user
RUN UV_PROJECT_ENVIRONMENT=/tmp/sec-10k-build-env \
    uv sync --python /usr/bin/python3.10 --project /home/user/sec_10k_financial_parsing/base/input/runtime_env --frozen \
    && rm -rf /tmp/sec-10k-build-env
USER root
