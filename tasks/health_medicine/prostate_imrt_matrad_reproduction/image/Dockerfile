# The release VM uses a clean checkout of this exact matRad commit.
FROM scratch AS matradsources
ADD --checksum=sha256:afe7d91a35aa412aa5ce795758686ef9161b3cbe65f2c559e14aacc002635d2f https://codeload.github.com/e0404/matRad/tar.gz/c014dc82d620bace0836eb8cc420fe33c19cdb87 /matrad.tar.gz

FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY assets/micromamba /usr/local/bin/micromamba
COPY rtplan-linux-64.lock /tmp/rtplan-linux-64.lock
COPY python-requirements.txt /tmp/python-requirements.txt
ENV MAMBA_ROOT_PREFIX=/home/user/.local/share/micromamba
RUN chmod +x /usr/local/bin/micromamba \
    && micromamba create -y -n rtplan-matrad --file /tmp/rtplan-linux-64.lock \
    && micromamba run -n rtplan-matrad python -m pip install --no-cache-dir -r /tmp/python-requirements.txt \
    && micromamba clean --all --yes \
    && mkdir -p /home/user/.local/bin \
    && ln -s /usr/local/bin/micromamba /home/user/.local/bin/micromamba \
    && chown -R user:user /home/user/.local \
    && rm /tmp/rtplan-linux-64.lock /tmp/python-requirements.txt

RUN --mount=type=bind,from=matradsources,source=/matrad.tar.gz,target=/tmp/matrad.tar.gz,readonly \
    mkdir -p /opt/matrad-c014dc82 \
    && tar -xzf /tmp/matrad.tar.gz -C /opt/matrad-c014dc82 --strip-components=1 \
    && ln /opt/matrad-c014dc82/thirdParty/IPOPT/ipopt.mexoct640a64 /opt/matrad-c014dc82/thirdParty/IPOPT/ipopt.mex
COPY --chown=user:user assets/input/ /home/user/prostate_imrt_matrad_reproduction/base/input/
COPY --chown=user:user assets/software/ /home/user/prostate_imrt_matrad_reproduction/base/software/
RUN chmod +x /home/user/prostate_imrt_matrad_reproduction/base/software/run_matrad.sh \
    && mkdir -p /home/user/prostate_imrt_matrad_reproduction/base/output \
    && chown -R user:user /home/user/prostate_imrt_matrad_reproduction/base /home/user/.cache/mamba
