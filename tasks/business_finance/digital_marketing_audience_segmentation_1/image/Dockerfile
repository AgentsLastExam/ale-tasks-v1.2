FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY --from=uv /uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/digital_marketing_audience_segmentation_1/base/input/
COPY --chown=user:user assets/software/ /home/user/digital_marketing_audience_segmentation_1/base/software/
RUN mkdir -p /home/user/digital_marketing_audience_segmentation_1/base/output \
    && chown -R user:user /home/user/digital_marketing_audience_segmentation_1/base

# Warm the locked runtime without pre-creating the project environment.
USER user
RUN UV_PROJECT_ENVIRONMENT=/tmp/audience-build-env \
    uv sync --python /usr/local/bin/python3 --project /home/user/digital_marketing_audience_segmentation_1/base/input/runtime_env --frozen \
    && rm -rf /tmp/audience-build-env
USER root
