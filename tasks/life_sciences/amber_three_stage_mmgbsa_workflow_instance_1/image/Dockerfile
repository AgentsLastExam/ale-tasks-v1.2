FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

# The v1.1 package installer used conda-forge AmberTools 23 and micromamba.
COPY assets/micromamba /usr/local/bin/micromamba
COPY ambertools-linux-64.lock /tmp/ambertools-linux-64.lock
ENV MAMBA_ROOT_PREFIX=/opt/micromamba
RUN chmod +x /usr/local/bin/micromamba \
    && micromamba create -y -p /opt/ambertools-23 --file /tmp/ambertools-linux-64.lock \
    && micromamba clean --all --yes \
    && rm /tmp/ambertools-linux-64.lock
COPY --chown=user:user assets/input/ /home/user/amber_three_stage_mmgbsa_workflow_instance_1/base/input/
COPY --chown=user:user assets/software/ /home/user/amber_three_stage_mmgbsa_workflow_instance_1/base/software/
RUN chmod +x /home/user/amber_three_stage_mmgbsa_workflow_instance_1/base/software/run_ambertools.sh \
    && mkdir -p /home/user/amber_three_stage_mmgbsa_workflow_instance_1/base/output \
    && chown -R user:user /home/user/amber_three_stage_mmgbsa_workflow_instance_1/base
