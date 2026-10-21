FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
RUN /opt/python/bin/python -m pip install --no-cache-dir \
      numpy==2.5.4 openslide-bin==4.0.1.2 openslide-python==1.4.6 \
      pillow==12.3.0 shapely==2.2.0 \
    && ln -s /opt/python/bin/python /usr/local/bin/python
# Own the directories before copying the slide to avoid duplicating its image layer.
RUN mkdir -p /home/user/wsi_tumor_localization_1/center_point/input \
             /home/user/wsi_tumor_localization_1/center_point/output \
    && chown -R user:user /home/user/wsi_tumor_localization_1
COPY --chown=user:user assets/input/ /home/user/wsi_tumor_localization_1/center_point/input/
