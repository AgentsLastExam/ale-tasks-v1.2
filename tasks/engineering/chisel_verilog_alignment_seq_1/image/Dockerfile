FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0
RUN apt-get update && apt-get install -y --no-install-recommends openjdk-17-jre-headless jq \
    && rm -rf /var/lib/apt/lists/* \
    && ln -s /usr/bin/python3 /usr/bin/python
RUN --mount=type=bind,source=assets/softwares/toolchain.tar,target=/tmp/toolchain.tar \
    --mount=type=bind,source=assets/softwares/coursier-cache.tar,target=/tmp/coursier-cache.tar \
    tar -xf /tmp/toolchain.tar -C /opt \
    && mv /opt/sbt-cache /home/user/.sbt \
    && mkdir -p /home/user/.cache \
    && tar -xf /tmp/coursier-cache.tar -C /home/user/.cache \
    && chown -R user:user /home/user/.sbt /home/user/.cache
COPY --chown=user:user assets/input/ /home/user/chisel_verilog_alignment_seq_1/base/input/
COPY --chown=user:user assets/software/ /home/user/chisel_verilog_alignment_seq_1/base/software/
RUN chmod 0755 /home/user/chisel_verilog_alignment_seq_1/base/software/* \
    && mkdir -p /home/user/chisel_verilog_alignment_seq_1/base/output \
    && chown -R user:user /home/user/chisel_verilog_alignment_seq_1/base
