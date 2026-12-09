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

# jsonschema with its date-time format checker (rfc3339-validator), for checking the report
# against input/output_schema.json: 21 of 32 v1.1 runs imported jsonschema, 12 of them found it
# missing and installed it from the network.
RUN python -m pip install --no-cache-dir \
        jsonschema==4.26.0 rfc3339-validator==0.1.4 attrs==26.1.0 \
        jsonschema-specifications==2025.9.1 referencing==0.37.0 rpds-py==2026.9.1 \
        typing-extensions==4.16.0

# Wireshark 4.4.14, the version v1.1's VM had, built from its release source under /usr:
# Ubuntu 22.04 ships 3.6.2, and the wireshark-dev stable PPA's last 4.4 build for 22.04 is
# 4.4.9 (it now carries 4.6). The Qt 6 GUI (`wireshark`, with its desktop entry), TShark,
# capinfos and the other command-line tools. The compilers and headers are removed again in
# the same step; the libraries the installed programs link against stay, and the step fails if
# any of them is missing afterwards.
ARG WIRESHARK_VERSION=4.4.14
ARG WIRESHARK_SHA256=c9113130bd2b37919fdcf575f710469ce391960baaff31911e3288469e6a8e8d
RUN set -eu; \
    runtime="libc-ares2 libpcap0.8 libsmi2ldbl libsnappy1v5 libmaxminddb0 libminizip1 libsbc1 \
        liblua5.4-0 libssh-gcrypt-4 libqt6core6 libqt6gui6 libqt6widgets6 libqt6network6 \
        libqt6printsupport6 libqt6multimedia6 libqt6core5compat6 libqt6dbus6 libqt6svg6 \
        qt6-qpa-plugins"; \
    build="cmake ninja-build flex bison g++ gcc make perl python3 libc-ares-dev libgcrypt20-dev \
        libglib2.0-dev libpcap-dev libpcre2-dev libspeexdsp-dev qt6-base-dev qt6-base-dev-tools \
        qt6-l10n-tools qt6-multimedia-dev qt6-tools-dev qt6-tools-dev-tools libqt6core5compat6-dev \
        libqt6svg6-dev libxkbcommon-dev libvulkan-dev freeglut3-dev libbrotli-dev libcap-dev \
        libgnutls28-dev libkrb5-dev liblz4-dev libmaxminddb-dev libminizip-dev libnghttp2-dev \
        libopus-dev libsbc-dev libsmi2-dev libsnappy-dev libxml2-dev libzstd-dev \
        libssh-gcrypt-dev liblua5.4-dev zlib1g-dev"; \
    apt-get update; \
    apt-get install -y --no-install-recommends $runtime; \
    added=""; for p in $build; do dpkg -s "$p" > /dev/null 2>&1 || added="$added $p"; done; \
    apt-get install -y --no-install-recommends $added; \
    curl -fsSL --retry 5 -o /tmp/wireshark.tar.xz \
        "https://2.na.dl.wireshark.org/src/all-versions/wireshark-${WIRESHARK_VERSION}.tar.xz"; \
    echo "${WIRESHARK_SHA256}  /tmp/wireshark.tar.xz" | sha256sum -c -; \
    mkdir /tmp/wireshark; \
    tar -xJf /tmp/wireshark.tar.xz -C /tmp/wireshark --strip-components=1; \
    cmake -S /tmp/wireshark -B /tmp/wireshark/build -G Ninja -DCMAKE_BUILD_TYPE=Release \
        -DCMAKE_INSTALL_PREFIX=/usr -DUSE_qt6=ON > /tmp/wireshark-build.log \
        || { tail -n 60 /tmp/wireshark-build.log; exit 1; }; \
    ninja -C /tmp/wireshark/build > /tmp/wireshark-build.log \
        || { tail -n 60 /tmp/wireshark-build.log; exit 1; }; \
    ninja -C /tmp/wireshark/build install > /dev/null; \
    cp /tmp/wireshark/build/install_manifest.txt /tmp/wireshark-installed.txt; \
    apt-get purge -y --auto-remove $added; \
    rm -rf /tmp/wireshark /tmp/wireshark.tar.xz /tmp/wireshark-build.log /var/lib/apt/lists/*; \
    ldconfig; \
    for f in $(cat /tmp/wireshark-installed.txt) \
            /usr/lib/x86_64-linux-gnu/qt6/plugins/platforms/libqxcb.so; do \
        if file -b "$f" | grep -q '^ELF'; then ldd "$f"; fi; \
    done > /tmp/wireshark-ldd.txt; \
    if grep 'not found' /tmp/wireshark-ldd.txt; then exit 1; fi; \
    rm /tmp/wireshark-installed.txt /tmp/wireshark-ldd.txt

# Wireshark's global preferences: no update check. Linux builds have no updater, so this only
# keeps the setting v1.1 needed on Windows, where an update dialog covered the GUI.
RUN printf '%s\n' '# Global preferences for this machine.' 'gui.update.enabled: FALSE' \
        > /usr/share/wireshark/preferences

# The desktop's time zone is America/Los_Angeles, as v1.1's VM was (Pacific Standard Time):
# Wireshark shows local time, the report asks for instants, so converting is part of the work.
RUN ln -sf /usr/share/zoneinfo/America/Los_Angeles /etc/localtime \
    && echo America/Los_Angeles > /etc/timezone
ENV TZ=America/Los_Angeles

# The task directory: v1.1's capture, the schema without file_hashes and the software notes
# rewritten for this machine (overrides/), an empty output directory, owned by the agent.
ARG BASE=/media/user/data/agenthle/computing_math/pcap_enterprise_triage_01/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN install -d -o user -g user ${BASE}/output \
    && chmod -R u+rwX,go+rX,go-w ${BASE} \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/computing_math \
        /media/user/data/agenthle/computing_math/pcap_enterprise_triage_01

# Smoke test, as the agent and with a throwaway home: the tools report 4.4.14, TShark dissects
# every frame of the capture, the GUI starts and loads it (offscreen, killed after 30 s),
# jsonschema checks date-times, and local time is Pacific.
USER user
RUN set -eu; \
    home=$(mktemp -d); export HOME="$home"; \
    pcap=${BASE}/input/capture_enhanced.pcap; \
    tshark -v | head -n 1 | grep -q '^TShark (Wireshark) 4.4.14 '; \
    capinfos -v | head -n 1 | grep -q '^Capinfos (Wireshark) 4.4.14 '; \
    QT_QPA_PLATFORM=offscreen wireshark --version | head -n 1 | grep -q '^Wireshark 4.4.14 '; \
    test "$(capinfos -c -M "$pcap" | awk '/packets:/ {print $NF}')" = 111930; \
    test "$(tshark -r "$pcap" -T fields -e frame.number | wc -l)" = 111930; \
    status=0; QT_QPA_PLATFORM=offscreen timeout 30 wireshark -r "$pcap" > /dev/null 2>&1 \
        || status=$?; \
    test "$status" = 124; \
    python -c "import json, jsonschema; v = jsonschema.Draft7Validator; \
s = json.load(open('${BASE}/input/output_schema.json')); v.check_schema(s); \
assert 'date-time' in v.FORMAT_CHECKER.checkers; \
assert not v.FORMAT_CHECKER.conforms('2024-12-17 02:31:23', 'date-time')"; \
    test "$(date -d @1734402683 +%H:%M:%S%z)" = 18:31:23-0800; \
    rm -rf "$home"
USER root
