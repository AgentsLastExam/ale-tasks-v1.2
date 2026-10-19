FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
COPY --from=uv /uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/power_10kv_feeder_reliability_001/base/input/
COPY --chown=user:user assets/software/ /home/user/power_10kv_feeder_reliability_001/base/software/
RUN chmod 0755 /home/user/power_10kv_feeder_reliability_001/base/software/bootstrap_uv_env.sh \
    && ln -s /usr/bin/python3 /usr/bin/python \
    && mkdir -p /home/user/power_10kv_feeder_reliability_001/base/output \
    && chown -R user:user /home/user/power_10kv_feeder_reliability_001/base
