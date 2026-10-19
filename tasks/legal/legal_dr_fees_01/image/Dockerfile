FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

# Preserve the PDF tools and search utility used in the recorded VM trajectory.
RUN sed -i -e 's|http://archive.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20261009T000000Z/|g' \
           -e 's|http://security.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20261009T000000Z/|g' \
           /etc/apt/sources.list \
    && apt-get update -o Acquire::Check-Valid-Until=false \
    && apt-get install -y --no-install-recommends poppler-utils=22.02.0-2ubuntu0.14 ripgrep=13.0.0-2ubuntu0.1 \
    && rm -rf /var/lib/apt/lists/* \
    && ln -s /usr/bin/python3.10 /usr/local/bin/python

COPY --from=uv /uv /usr/local/bin/uv
# The v1.1 wrapper uses the VM's Debian Python 3.12.13, whose system site has
# no pymupdf. Keep it distinct from ALE's own /usr/local/bin/python3.
COPY assets/software/python3.12-vm /usr/bin/python3.12
COPY assets/python3.12-stdlib/ /usr/lib/python3.12/
COPY --chown=user:user assets/input/ /home/user/legal_dr_fees_01/base/input/
COPY --chown=user:user assets/software/ /home/user/legal_dr_fees_01/base/software/
RUN rm /home/user/legal_dr_fees_01/base/software/python3.12-vm \
    && chmod 0755 /usr/bin/python3.12 /home/user/legal_dr_fees_01/base/software/python3.12 \
    && mkdir -p /home/user/legal_dr_fees_01/base/output \
    && chown -R user:user /home/user/legal_dr_fees_01/base
