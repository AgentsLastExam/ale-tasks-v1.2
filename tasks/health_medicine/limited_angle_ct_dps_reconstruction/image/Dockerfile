FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
COPY --from=uv /uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/limited_angle_ct_dps_reconstruction/base/input/
COPY --chown=user:user assets/software/ /home/user/limited_angle_ct_dps_reconstruction/base/software/
COPY assets/vendor/ /tmp/leap-vendor/
RUN apt-get update -qq && DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends python3.10-venv \
    && rm -rf /var/lib/apt/lists/* \
    && uv pip install --system --python /usr/bin/python3.10 --index-url https://download.pytorch.org/whl/cpu torch==2.11.0+cpu \
    && uv pip install --system --python /usr/bin/python3.10 numpy==2.2.6 scipy==1.15.3 scikit-image==0.25.2 imageio==2.37.3 \
    && cp /tmp/leap-vendor/* /usr/local/lib/python3.10/dist-packages/ \
    && rm -rf /tmp/leap-vendor \
    && ln -s python3 /usr/bin/python \
    && chmod 0755 /home/user/limited_angle_ct_dps_reconstruction/base/software/*.sh \
    && mkdir -p /home/user/limited_angle_ct_dps_reconstruction/base/output \
    && chown -R user:user /home/user/.cache/uv \
    && chown -R user:user /home/user/limited_angle_ct_dps_reconstruction \
    && /usr/bin/python3.10 -c 'from leaptorch import Projector; Projector(use_gpu=False, batch_size=1)'
