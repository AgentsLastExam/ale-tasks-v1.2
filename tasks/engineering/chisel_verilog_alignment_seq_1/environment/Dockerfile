FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# ---- common tools: identical in every v1.1 Linux Task, so Docker builds them once ----
# One Python for the agent: python, python3 and pip are the base's /opt/python 3.12.
# /usr/local goes back to root: the base leaves it to the agent account, and root's PATH
# finds python3 there (AgentsLastExam/ale#135).
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        file unzip zip p7zip-full xz-utils bzip2 jq bc ripgrep tree sqlite3 poppler-utils \
        xdotool wmctrl xxd time \
    && rm -rf /var/lib/apt/lists/* \
    && ln -s /opt/python/bin/python3 /usr/local/bin/python \
    && ln -s /opt/python/bin/pip3 /usr/local/bin/pip \
    && chown -R root:root /usr/local
# ---- end of the common tools ----

# ---- standard Python packages: identical wherever a Task brings no runtime of its own ----
RUN python -m pip install --no-cache-dir \
        numpy==2.5.4 scipy==1.18.1 pandas==3.1.1 matplotlib==3.11.2 openpyxl==3.1.5 pyyaml==6.0.3
# ---- end of the standard Python packages ----

# The EDA tools v1.1's VM had, at v1.1's paths:
# - OSS CAD Suite 2026-04-22 (Yosys 0.64+77) in /opt/oss-cad-suite-20260422. Ubuntu 22.04's
#   Yosys is too old for the `read_verilog -sv`, `miter` and `sat -tempinduct` flow TASK.md names.
# - CIRCT 1.138.0's firtool release bundle (firrtl-bin-linux-x64: firtool, circt-opt,
#   circt-translate, circt-verilog, circt-synth, circt-test, circt-reduce, om-linker and
#   domaintool, all static) in /opt/firtool-1.138.0, the nine programs v1.1's
#   /opt/firtool-1.138.0/bin held, byte for byte the same sizes. The release's
#   circt-full-shared build needs glibc 2.38 (Ubuntu 22.04 has 2.35); circt-full-static is the
#   same programs plus LLVM's tools, static libraries and headers (4 GB).
# The suite's bin/ scripts locate the suite from their own directory, so PATH gets small
# wrappers rather than links.
ARG OSS_CAD_URL=https://github.com/YosysHQ/oss-cad-suite-build/releases/download/2026-04-22/oss-cad-suite-linux-x64-20260422.tgz
ARG OSS_CAD_SHA256=5ce9b9636dc5ae4d04b6fc258a5f512cc3c20298daff422b57e4d997121f43f8
ARG CIRCT_URL=https://github.com/llvm/circt/releases/download/firtool-1.138.0/firrtl-bin-linux-x64.tar.gz
ARG CIRCT_SHA256=d0e10b277ebedbefeca50cdaaa4650a67b0b5a6bf27f1cfd6645f308f6215a2a
RUN apt-get update \
    && apt-get install -y --no-install-recommends ca-certificates curl \
    && rm -rf /var/lib/apt/lists/* \
    && curl -fsSL --retry 5 -o /tmp/oss-cad-suite.tgz "$OSS_CAD_URL" \
    && echo "$OSS_CAD_SHA256  /tmp/oss-cad-suite.tgz" | sha256sum -c - \
    && mkdir /opt/oss-cad-suite-20260422 \
    && tar xzf /tmp/oss-cad-suite.tgz -C /opt/oss-cad-suite-20260422 --strip-components=1 \
        --no-same-owner \
    && rm /tmp/oss-cad-suite.tgz \
    && curl -fsSL --retry 5 -o /tmp/circt.tar.gz "$CIRCT_URL" \
    && echo "$CIRCT_SHA256  /tmp/circt.tar.gz" | sha256sum -c - \
    && tar xzf /tmp/circt.tar.gz -C /opt --no-same-owner \
    && rm /tmp/circt.tar.gz \
    && chmod -R go-w /opt/oss-cad-suite-20260422 /opt/firtool-1.138.0 \
    && for t in yosys yosys-abc yosys-smtbmc yosys-witness sby eqy iverilog vvp verilator; do \
        printf '#!/bin/sh\nexec /opt/oss-cad-suite-20260422/bin/%s "$@"\n' "$t" > /usr/local/bin/$t \
        && chmod 0755 /usr/local/bin/$t; \
    done \
    && for t in firtool circt-opt circt-translate circt-verilog circt-synth circt-test circt-reduce \
            om-linker domaintool; do \
        ln -s /opt/firtool-1.138.0/bin/$t /usr/local/bin/$t; \
    done

# The v1.1 task directory: input/workdir/{src,generated} and the software/ wrappers from the
# v1.1 data release (assets/), with this rebuild's TASK.md, software/python and
# software/README.txt (overrides/). Left out: reference.7z, input/workdir/output/ (TASK.md now
# names base/output/ only) and software/sbt (v1.1's sbt had no Chisel dependencies cached, and
# the FIRRTL is given). Owned by the agent, directories 0755, files 0644, wrappers 0755.
ARG BASE=/media/user/data/agenthle/engineering/chisel_verilog_alignment_seq_1/base
COPY --chown=user:user assets/base/ ${BASE}/
COPY --chown=user:user overrides/ ${BASE}/
RUN chmod -R u=rwX,go=rX ${BASE} \
    && chmod 0755 ${BASE}/software/firtool ${BASE}/software/yosys ${BASE}/software/python \
        ${BASE}/software/jq \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/engineering \
        /media/user/data/agenthle/engineering/chisel_verilog_alignment_seq_1 ${BASE}

# Smoke test as the agent with a scratch HOME: every tool prints its version, firtool reproduces
# optimized.sv and the unoptimized emission, and Yosys proves one equal wire.
COPY smoke_test.sh /tmp/smoke_test.sh
RUN su user -s /bin/bash -c "HOME=/tmp/smoke-home bash /tmp/smoke_test.sh ${BASE}" \
    && rm -rf /tmp/smoke_test.sh /tmp/smoke-home
