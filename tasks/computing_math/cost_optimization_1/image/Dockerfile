FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY assets/uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/cost_optimization_1/base/input/
COPY --chown=user:user assets/software/ /home/user/cost_optimization_1/base/software/
RUN chmod 0755 /usr/local/bin/uv /home/user/cost_optimization_1/base/software/python_cost_optimization.sh \
    && mkdir -p /home/user/cost_optimization_1/base/output \
    && chown -R user:user /home/user/cost_optimization_1/base

# Recreate the Python 3.10.12/pandas 2.3.3 runtime named by the staged wrapper.
USER user
RUN UV_PROJECT_ENVIRONMENT=/home/user/cost_optimization_1/base/.runtime/python-3.10.12-pandas-2.3.3 \
    uv sync --frozen --python /usr/bin/python3.10 --project /home/user/cost_optimization_1/base/input/runtime_env
USER root
