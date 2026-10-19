FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
RUN /opt/python/bin/python -m pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.11.0+cpu \
    && /opt/python/bin/python -m pip install --no-cache-dir numpy==2.4.4 \
    && ln -s /opt/python/bin/python /usr/local/bin/python
COPY --chown=user:user assets/input/ /home/user/dit_pipeline_cfg_alignment_fid_256_001/base/input/
COPY --chown=user:user assets/software/ /home/user/dit_pipeline_cfg_alignment_fid_256_001/base/software/
RUN mkdir -p /home/user/dit_pipeline_cfg_alignment_fid_256_001/base/output \
    && chown -R user:user /home/user/dit_pipeline_cfg_alignment_fid_256_001
