FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
RUN apt-get update \
    && apt-get install -y --no-install-recommends poppler-utils ripgrep \
    && rm -rf /var/lib/apt/lists/*
COPY --chown=user:user assets/input/ /home/user/paper_reproduction_instance_1/base/input/
COPY --chown=user:user assets/software/ /home/user/paper_reproduction_instance_1/base/software/
RUN mkdir -p /home/user/paper_reproduction_instance_1/base/output \
      /media/user/data/agenthle/computing_math/paper_reproduction_instance_1 \
    && ln -s /home/user/paper_reproduction_instance_1/base \
      /media/user/data/agenthle/computing_math/paper_reproduction_instance_1/base \
    && chown user:user /home/user/paper_reproduction_instance_1 \
      /home/user/paper_reproduction_instance_1/base \
      /home/user/paper_reproduction_instance_1/base/output \
    && find /home/user/paper_reproduction_instance_1 \
      \( ! -user user -o ! -group user \) -print -quit > /tmp/paper-wrong-owner \
    && test ! -s /tmp/paper-wrong-owner \
    && rm /tmp/paper-wrong-owner \
    && chmod +x /home/user/paper_reproduction_instance_1/base/software/python \
      /home/user/paper_reproduction_instance_1/base/software/.venv/bin/python* \
      /home/user/paper_reproduction_instance_1/base/software/.venv/bin/pip* \
      /home/user/paper_reproduction_instance_1/base/software/.venv/bin/wheel \
    && /home/user/paper_reproduction_instance_1/base/software/python -c 'import sys; assert sys.version_info[:2] == (3, 10)'
