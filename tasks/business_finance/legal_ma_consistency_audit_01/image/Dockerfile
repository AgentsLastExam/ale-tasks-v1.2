FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0 AS vm-pillow

RUN sed -i -e 's|http://archive.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20240401T000000Z/|g' \
           -e 's|http://security.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20240401T000000Z/|g' \
           /etc/apt/sources.list \
    && apt-get update -o Acquire::Check-Valid-Until=false \
    && cd /tmp \
    && apt-get download python3-pil=9.0.1-1ubuntu0.2

FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

# Match the tools and Python imaging support observed in the VM trajectory.
COPY --from=vm-pillow /tmp/python3-pil_*.deb /tmp/
RUN sed -i -e 's|http://archive.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20261009T000000Z/|g' \
           -e 's|http://security.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20261009T000000Z/|g' \
           /etc/apt/sources.list \
    && apt-get update -o Acquire::Check-Valid-Until=false \
    && apt-get install -y --no-install-recommends \
       poppler-utils=22.02.0-2ubuntu0.14 ripgrep=13.0.0-2ubuntu0.1 /tmp/python3-pil_*.deb \
    && rm -rf /var/lib/apt/lists/* /tmp/python3-pil_*.deb \
    && ln -s /usr/bin/python3.10 /usr/bin/python \
    && ln -s /usr/bin/python3.10 /usr/local/bin/python

COPY --chown=user:user assets/input/ /home/user/legal_ma_consistency_audit_01/base/input/
COPY --chown=user:user assets/software/ /home/user/legal_ma_consistency_audit_01/base/software/
RUN chmod 0755 /home/user/legal_ma_consistency_audit_01/base/software/python \
    && mkdir -p /home/user/legal_ma_consistency_audit_01/base/output \
    && chown -R user:user /home/user/legal_ma_consistency_audit_01/base
