FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
COPY --from=uv /uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/ct_geometry_calibration_catphan/instance_1/input/
COPY --chown=user:user assets/software/ /home/user/ct_geometry_calibration_catphan/instance_1/software/
COPY assets/vendor/ /tmp/leap-vendor/
RUN uv pip install --system --python /usr/bin/python3.10 --index-url https://download.pytorch.org/whl/cpu torch==2.11.0+cpu \
    && uv pip install --system --python /usr/bin/python3.10 numpy==2.2.6 scipy==1.15.3 scikit-image==0.25.2 imageio==2.37.3 \
    && cp /tmp/leap-vendor/* /usr/local/lib/python3.10/dist-packages/ \
    && rm -rf /tmp/leap-vendor \
    && ln -s python3 /usr/bin/python \
    && chmod 0755 /home/user/ct_geometry_calibration_catphan/instance_1/software/python \
    && mkdir -p /home/user/ct_geometry_calibration_catphan/instance_1/output \
    && chown -R user:user /home/user/ct_geometry_calibration_catphan \
    && /usr/bin/python3.10 -c 'from leaptorch import Projector; Projector(use_gpu=False, batch_size=1)'
WORKDIR /home/user/ct_geometry_calibration_catphan/instance_1
