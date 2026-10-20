FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

# Install the v1.1 tool releases and the same Java 17 patch release. Archives
# are verified before unpacking and are not retained in the image layer.
COPY materialize_assets.py asset-sources.json sbt-boot.lock.json coursier-inventory.json /tmp/chisel-source/
RUN python3 /tmp/chisel-source/materialize_assets.py --runtime-only /tmp/chisel-assets /tmp/chisel-cache \
    && echo 'd0e10b277ebedbefeca50cdaaa4650a67b0b5a6bf27f1cfd6645f308f6215a2a  /tmp/chisel-assets/runtime/firrtl-bin-linux-x64.tar.gz' | sha256sum -c - \
    && echo '5ce9b9636dc5ae4d04b6fc258a5f512cc3c20298daff422b57e4d997121f43f8  /tmp/chisel-assets/runtime/oss-cad-suite-linux-x64-20260422.tgz' | sha256sum -c - \
    && echo 'c57cae60c2122ca1bba77184dfb4d0d25fc6c18805394ab36ab6208b0c0f262f  /tmp/chisel-assets/runtime/sbt-1.9.9.tgz' | sha256sum -c - \
    && echo '4359bb39bb15f97542cce1845af1cefd1010205b5f54f39c4717206b4819913e  /tmp/chisel-assets/runtime/openjdk-17-jre-headless_17.0.18+8-1~22.04.1_amd64.deb' | sha256sum -c - \
    && sed -i -e 's|http://archive.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20260416T000000Z/|g' \
              -e 's|http://security.ubuntu.com/ubuntu/|https://snapshot.ubuntu.com/ubuntu/20260416T000000Z/|g' \
              /etc/apt/sources.list \
    && apt-get update -o Acquire::Check-Valid-Until=false \
    && apt-get install -y --allow-downgrades --no-install-recommends \
       /tmp/chisel-assets/runtime/openjdk-17-jre-headless_17.0.18+8-1~22.04.1_amd64.deb jq python-is-python3 \
    && rm -rf /var/lib/apt/lists/* \
    && tar -xzf /tmp/chisel-assets/runtime/firrtl-bin-linux-x64.tar.gz -C /opt \
    && tar -xzf /tmp/chisel-assets/runtime/oss-cad-suite-linux-x64-20260422.tgz -C /opt \
    && mv /opt/oss-cad-suite /opt/oss-cad-suite-20260422 \
    && tar -xzf /tmp/chisel-assets/runtime/sbt-1.9.9.tgz -C /opt \
    && mv /opt/sbt /opt/sbt-1.9.9 \
    && echo 'ecf4eaacabf7242eab520e648dc624fcf8c1a444a4532ca9f0adfd7ce2035d10  /opt/firtool-1.138.0/bin/firtool' | sha256sum -c - \
    && echo 'd6c7562d47eab71f8d9e67fb85ba043664275363b8cbe562059062f8ca18508b  /opt/oss-cad-suite-20260422/libexec/yosys' | sha256sum -c - \
    && echo '6418392e2e10ab781bb2ea20d6c42368abf0b33432681952ee01aa3193a2bed1  /opt/sbt-1.9.9/bin/sbt' | sha256sum -c - \
    && mkdir -p /home/user/.sbt /home/user/.cache \
    && cp -a /tmp/chisel-assets/sbt/. /home/user/.sbt/ \
    && cp -a /tmp/chisel-assets/coursier/. /home/user/.cache/ \
    && chown -R user:user /home/user/.sbt /home/user/.cache \
    && rm -rf /tmp/chisel-assets /tmp/chisel-cache /tmp/chisel-source

COPY --chown=user:user assets/input/ /home/user/chisel_verilog_alignment_seq_1/base/input/
COPY --chown=user:user assets/software/ /home/user/chisel_verilog_alignment_seq_1/base/software/
RUN chmod 0755 /home/user/chisel_verilog_alignment_seq_1/base/software/* \
    && mkdir -p /home/user/chisel_verilog_alignment_seq_1/base/output \
    && chown -R user:user /home/user/chisel_verilog_alignment_seq_1/base

# Prove that the prewarmed sbt and Chisel dependency closure works with no network.
USER user
RUN --network=none mkdir -p /tmp/ale-chisel-check/project /tmp/ale-chisel-check/src/main/scala \
    && printf '%s\n' 'scalaVersion := "2.13.12"' 'libraryDependencies += "org.chipsalliance" %% "chisel" % "6.5.0"' > /tmp/ale-chisel-check/build.sbt \
    && printf '%s\n' 'sbt.version=1.9.9' > /tmp/ale-chisel-check/project/build.properties \
    && cp /home/user/chisel_verilog_alignment_seq_1/base/input/workdir/src/main/scala/Fifo.scala /tmp/ale-chisel-check/src/main/scala/ \
    && cd /tmp/ale-chisel-check \
    && JAVA_TOOL_OPTIONS='-Xmx1024m -XX:ActiveProcessorCount=2' /opt/sbt-1.9.9/bin/sbt -batch 'set offline := true' compile \
    && rm -rf /tmp/ale-chisel-check
USER root
