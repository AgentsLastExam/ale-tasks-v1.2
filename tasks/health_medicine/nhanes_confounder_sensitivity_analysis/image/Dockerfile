FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY assets/uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/nhanes_confounder_sensitivity_analysis/base/input/
COPY --chown=user:user assets/software/ /home/user/nhanes_confounder_sensitivity_analysis/base/software/
ENV PATH="/home/user/.local/bin:${PATH}"
RUN chmod 0755 /usr/local/bin/uv /home/user/nhanes_confounder_sensitivity_analysis/base/software/python_with_task_deps.sh \
    && mkdir -p /home/user/nhanes_confounder_sensitivity_analysis/base/output \
    && chown -R user:user /home/user/nhanes_confounder_sensitivity_analysis/base

# Match the Python selected by the original wrapper and warm its task cache.
USER user
RUN uv python install 3.11.15 \
    && UV_CACHE_DIR=/home/user/nhanes_confounder_sensitivity_analysis/base/.runtime/.uv-cache \
    UV_PYTHON_INSTALL_DIR=/tmp/nhanes-build-python UV_PROJECT_ENVIRONMENT=/tmp/nhanes-build-env \
    uv sync --frozen --project /home/user/nhanes_confounder_sensitivity_analysis/base/input/runtime_env \
    && rm -rf /tmp/nhanes-build-env
USER root
