FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY --chown=user:user assets/input/ /home/user/llm_ecosystem_privacy_audit_realdata_1/base/input/
COPY --chown=user:user assets/software/ /home/user/llm_ecosystem_privacy_audit_realdata_1/base/software/
RUN ln -s /usr/bin/python3.10 /usr/bin/python \
    && chmod 0755 /home/user/llm_ecosystem_privacy_audit_realdata_1/base/software/python \
    && mkdir -p /home/user/llm_ecosystem_privacy_audit_realdata_1/base/output \
    && chown -R user:user /home/user/llm_ecosystem_privacy_audit_realdata_1/base
