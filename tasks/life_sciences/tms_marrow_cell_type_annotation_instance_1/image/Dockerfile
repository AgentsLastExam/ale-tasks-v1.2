FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
COPY assets/uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/tms_marrow_cell_type_annotation_instance_1/base/input/
RUN mkdir -p /home/user/tms_marrow_cell_type_annotation_instance_1/base/output \
    && chown -R user:user /home/user/tms_marrow_cell_type_annotation_instance_1 \
    && ln -s /opt/python/bin/python3.12 /usr/bin/python3.12 \
    && chmod +x /usr/local/bin/uv
