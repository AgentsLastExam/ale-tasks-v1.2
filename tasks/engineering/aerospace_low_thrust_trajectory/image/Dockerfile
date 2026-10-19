FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
COPY --from=uv /uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/aerospace_low_thrust_trajectory/base/input/
COPY --chown=user:user assets/software/ /home/user/aerospace_low_thrust_trajectory/base/software/
RUN chmod 0755 /home/user/aerospace_low_thrust_trajectory/base/software/python /home/user/aerospace_low_thrust_trajectory/base/software/uv \
    && mkdir -p /home/user/aerospace_low_thrust_trajectory/base/output \
    && chown -R user:user /home/user/aerospace_low_thrust_trajectory/base
