FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY --from=uv /uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/digital_marketing_ab_test_analysis_1/base/input/
COPY --chown=user:user assets/software/ /home/user/digital_marketing_ab_test_analysis_1/base/software/

# The archived agent used the task's Python 3.12 lockfile. Warm the uv cache
# without pre-creating the project's .venv or exposing any reference outputs.
RUN mkdir -p /home/user/digital_marketing_ab_test_analysis_1/base/output \
    && chown -R user:user /home/user/digital_marketing_ab_test_analysis_1/base
USER user
RUN UV_PROJECT_ENVIRONMENT=/tmp/ab-test-build-env \
    uv sync --python /usr/local/bin/python3 --project /home/user/digital_marketing_ab_test_analysis_1/base/input/runtime_env --frozen \
    && rm -rf /tmp/ab-test-build-env
USER root
