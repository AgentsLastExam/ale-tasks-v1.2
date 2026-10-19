FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

# The original VM includes LibreOffice Calc. Its system Python has no openpyxl;
# do not silently add it, because that changes how the solver reads the inputs.
RUN sed -i -e 's|http://archive.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20260501T000000Z/|g' \
           -e 's|http://security.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20260501T000000Z/|g' \
           /etc/apt/sources.list \
    && apt-get update -o Acquire::Check-Valid-Until=false \
    && apt-get install -y --no-install-recommends libreoffice-calc=1:7.3.7-0ubuntu0.22.04.10 \
    && rm -rf /var/lib/apt/lists/* \
    && ln -s /usr/bin/python3.10 /usr/local/bin/python

COPY --chown=user:user assets/input/ /home/user/basel_operational_risk_bia_cn/base/input/
COPY --chown=user:user assets/software/ /home/user/basel_operational_risk_bia_cn/base/software/
RUN mkdir -p /home/user/basel_operational_risk_bia_cn/base/output \
    && chown -R user:user /home/user/basel_operational_risk_bia_cn/base \
    && chmod 0755 /home/user/basel_operational_risk_bia_cn/base/software/libreoffice \
                  /home/user/basel_operational_risk_bia_cn/base/software/python3
