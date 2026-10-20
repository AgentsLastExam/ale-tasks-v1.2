FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

# Preserve the PDF and search tools used by the archived VM run.
RUN sed -i -e 's|http://archive.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20261009T000000Z/|g' \
           -e 's|http://security.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20261009T000000Z/|g' \
           /etc/apt/sources.list \
    && apt-get update -o Acquire::Check-Valid-Until=false \
    && apt-get install -y --no-install-recommends poppler-utils=22.02.0-2ubuntu0.14 ripgrep=13.0.0-2ubuntu0.1 \
    && rm -rf /var/lib/apt/lists/*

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
