FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
# Keep ALE's system Python untouched. The task requires legacy pickled
# scikit-learn models, so supply the exact Python 3.7 environment separately.
COPY assets/runtime/micromamba /usr/local/bin/micromamba
COPY python37-linux-64.lock python37-requirements.txt /tmp/
ENV MAMBA_ROOT_PREFIX=/opt/micromamba
RUN chmod +x /usr/local/bin/micromamba \
    && micromamba create -y -p /opt/idp-python37 --file /tmp/python37-linux-64.lock \
    && /opt/idp-python37/bin/python -m pip install --no-cache-dir --require-hashes -r /tmp/python37-requirements.txt \
    && ln -s /opt/idp-python37/bin/python /usr/local/bin/python3.7 \
    && micromamba clean -a -y \
    && rm /tmp/python37-linux-64.lock /tmp/python37-requirements.txt
COPY --chown=user:user assets/input/ /home/user/idp_ensemble_scoring/default/input/
RUN mkdir -p /home/user/idp_ensemble_scoring/default/output \
    && chown user:user /home/user/idp_ensemble_scoring/default/output
