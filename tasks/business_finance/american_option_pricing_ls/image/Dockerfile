FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY --from=uv /uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/american_option_pricing_ls/base/input/
COPY --chown=user:user assets/software/ /home/user/american_option_pricing_ls/base/software/
RUN mkdir -p /home/user/american_option_pricing_ls/base/output \
    && chown -R user:user /home/user/american_option_pricing_ls/base \
    && chmod 0755 /home/user/american_option_pricing_ls/base/software/python.sh \
    && python3 -m pip install --no-cache-dir numpy==1.26.4

# Warm the original lockfile's Python 3.10 dependencies; the task wrapper
# still creates its runtime in the output directory, as in v1.1.
USER user
RUN UV_PROJECT_ENVIRONMENT=/tmp/option-build-env \
    uv sync --python /usr/bin/python3.10 --project /home/user/american_option_pricing_ls/base/input/runtime_env --frozen \
    && rm -rf /tmp/option-build-env
USER root
