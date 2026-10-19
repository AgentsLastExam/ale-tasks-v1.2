FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
COPY --from=uv /uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/spatial_transcriptomics_spatial_domain_identification/base/input/
COPY --chown=user:user assets/software/ /home/user/spatial_transcriptomics_spatial_domain_identification/base/software/
RUN mkdir -p /home/user/spatial_transcriptomics_spatial_domain_identification/base/output \
    && ln -s /opt/python/bin/python3.12 /usr/local/bin/python3.12 \
    && chmod +x /home/user/spatial_transcriptomics_spatial_domain_identification/base/software/uv \
                /home/user/spatial_transcriptomics_spatial_domain_identification/base/software/python3.12 \
    && chown -R user:user /home/user/spatial_transcriptomics_spatial_domain_identification
