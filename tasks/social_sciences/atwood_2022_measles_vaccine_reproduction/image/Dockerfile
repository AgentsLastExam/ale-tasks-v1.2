FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

RUN set -eu; \
    curl -fLsS --retry 3 --connect-timeout 20 https://github.com/astral-sh/uv/releases/download/0.11.3/uv-x86_64-unknown-linux-gnu.tar.gz -o /tmp/uv-release.tar.gz; \
    echo "c0f3236f146e55472663cfbcc9be3042a9f1092275bbe3fe2a56a6cbfd3da5ce  /tmp/uv-release.tar.gz" | sha256sum -c -; \
    tar -xzOf /tmp/uv-release.tar.gz uv-x86_64-unknown-linux-gnu/uv > /usr/local/bin/uv; \
    echo "fa5fc652fa5ed5b44fa8e7dda507f27975c02f59643787fd8ab4bf36f1ba7438  /usr/local/bin/uv" | sha256sum -c -; \
    chmod 0755 /usr/local/bin/uv; \
    rm /tmp/uv-release.tar.gz

# Preserve the preinstalled PDF, OCR, archive and system-Python tools used in
# the archived trajectory, including the task-local wrapper entry points.
RUN sed -i -e 's|http://archive.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20261009T000000Z/|g' \
           -e 's|http://security.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20261009T000000Z/|g' \
           /etc/apt/sources.list \
    && apt-get update -o Acquire::Check-Valid-Until=false \
    && apt-get install -y --no-install-recommends poppler-utils=22.02.0-2ubuntu0.14 \
       tesseract-ocr tesseract-ocr-eng unzip python-is-python3 python3-jsonschema \
    && rm -rf /var/lib/apt/lists/*
COPY --chown=user:user assets/input/ /home/user/atwood_2022_measles_vaccine_reproduction/base/input/
COPY --chown=user:user assets/software/ /home/user/atwood_2022_measles_vaccine_reproduction/base/software/
ENV PATH="/opt/cua-server/.venv/bin:/home/user/.local/bin:${PATH}"
RUN chmod 0755 /home/user/atwood_2022_measles_vaccine_reproduction/base/software/python \
       /home/user/atwood_2022_measles_vaccine_reproduction/base/software/pdftotext \
       /home/user/atwood_2022_measles_vaccine_reproduction/base/software/unzip \
    && mkdir -p /home/user/atwood_2022_measles_vaccine_reproduction/base/output \
    && chown -R user:user /home/user/atwood_2022_measles_vaccine_reproduction/base \
    && uv python install 3.14.3 \
    && uv venv --python 3.14.3 /opt/cua-server/.venv \
    && uv pip install --python /opt/cua-server/.venv/bin/python numpy==2.4.4 pandas==3.0.2 Pillow==12.2.0 jsonschema==4.26.0 \
    && chown -R user:user /opt/cua-server/.venv /home/user/.cache/uv /home/user/.local
USER user
RUN uv pip install --python /usr/bin/python3 --target /home/user/.local/lib/python3.10/site-packages \
    numpy==2.2.6 pandas==2.3.3 scipy==1.15.3 statsmodels==0.14.6 patsy==1.0.2
USER root
