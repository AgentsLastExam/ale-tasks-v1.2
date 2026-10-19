FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
# Retain the Python executable and stdlib behind the original task wrapper.
COPY assets/python3.12-vm /usr/bin/python3.12
COPY assets/python3.12-stdlib/ /usr/lib/python3.12/
COPY --chown=user:user assets/input/ /home/user/marc_remediation_folio_overlay/base/input/
COPY --chown=user:user assets/software/ /home/user/marc_remediation_folio_overlay/base/software/
RUN chmod 0755 /usr/bin/python3.12 /home/user/marc_remediation_folio_overlay/base/software/python3.12 \
    && mkdir -p /home/user/marc_remediation_folio_overlay/base/output \
    && chown -R user:user /home/user/marc_remediation_folio_overlay/base
