FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
COPY --from=uv /uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/mp_checkpoint_consolidation_v2/base/input/
COPY --chown=user:user assets/software/ /home/user/mp_checkpoint_consolidation_v2/base/software/
RUN uv pip install --system --python /usr/bin/python3.10 --index-url https://download.pytorch.org/whl/cpu torch==2.11.0+cpu \
    && uv pip install --system --python /usr/bin/python3.10 safetensors==0.7.0 numpy==2.2.6 packaging==25.0 \
    && ln -s python3 /usr/bin/python \
    && mkdir -p /media/user/data/agenthle/computing_math/mp_checkpoint_consolidation_v2 \
    && ln -s /home/user/mp_checkpoint_consolidation_v2/base /media/user/data/agenthle/computing_math/mp_checkpoint_consolidation_v2/base \
    && mkdir -p /home/user/mp_checkpoint_consolidation_v2/base/output \
    && chown -R user:user /home/user/.cache/uv /home/user/mp_checkpoint_consolidation_v2
