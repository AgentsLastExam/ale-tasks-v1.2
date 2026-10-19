FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
COPY --from=uv /uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/sumo_urban_am_peak_calibration/base/input/
COPY --chown=user:user assets/software/ /home/user/sumo_urban_am_peak_calibration/base/software/
RUN chmod 0755 /home/user/sumo_urban_am_peak_calibration/base/software/*.sh \
    && mkdir -p /home/user/sumo_urban_am_peak_calibration/base/output \
    && chown -R user:user /home/user/sumo_urban_am_peak_calibration/base
