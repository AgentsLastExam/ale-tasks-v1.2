FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# ---- common tools: identical in every v1.1 Linux Task, so Docker builds them once ----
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

# Pillow 11.3.0, six 1.17.0 and python-xlib 0.33 came with the base image's /opt/python up to
# 0.1.1, where the accepted runs had them; 0.1.3 no longer ships them, so they are pinned here.
RUN python -m pip install --no-cache-dir pillow==11.3.0 six==1.17.0 python-xlib==0.33 \
    && python -m pip check

# The readers the inputs need, which v1.1's VM lacked (26 of its 34 runs installed pyBigWig over
# the network and 7 downloaded the Kent tools; one run fabricated its signal without a reader):
# bcftools and tabix 1.13, v1.1's versions, and, to render the SVG for a visual check,
# rsvg-convert (librsvg 2.52.5), ImageMagick and xmllint.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        bcftools=1.13-1 tabix=1.13+ds-2build1 librsvg2-bin=2.52.5+dfsg-3ubuntu0.2 \
        imagemagick=8:6.9.11.60+dfsg-1.3ubuntu0.22.04.5 libxml2-utils=2.9.13+dfsg-1ubuntu0.14 \
    && rm -rf /var/lib/apt/lists/*

# UCSC's bigWigToBedGraph, bigWigInfo and bigWigSummary, kent source version 506 (the build
# hgdownload.soe.ucsc.edu/admin/exe/linux.x86_64/ served on 2026-11-23, kept in assets/), the
# programs seven v1.1 runs downloaded from there; it has the -range option two of them used.
COPY --chown=root:root --chmod=0755 assets/kent/ /usr/local/bin/
RUN cd /usr/local/bin \
    && printf '%s\n' \
        '34d745efdfad28155cb4235b9bb9fc01924efe20f5e667544bd9e4ebc18da80d  bigWigToBedGraph' \
        '8857c24f8a8de648b559c996233e6ee55ff695cbc01002ed0d7467dfc66c5732  bigWigInfo' \
        '4d55f60b19afdb189a4d576f7dec0c3ff5c0953c747cd477ebc71738bf6bd2b0  bigWigSummary' \
        | sha256sum -c -

# pyBigWig 0.3.26 (the version most v1.1 runs installed; built with NumPy support), pysam 0.24.1
# (two v1.1 runs installed it to read the VCF), lxml (v1.1's system Python had it; two runs
# edited SVG with it) and CairoSVG 2.9.1 (nine v1.1 configurations installed it to preview the
# SVG), with their dependencies at the versions pip resolves; the cairosvg command is linked
# onto the agent's PATH.
RUN python -m pip install --no-cache-dir \
        pyBigWig==0.3.26 pysam==0.24.1 lxml==6.0.2 \
        CairoSVG==2.9.1 cairocffi==1.7.1 cffi==2.1.1 cssselect2==0.10.1 \
        defusedxml==0.7.1 pycparser==3.12 tinycss2==1.5.1 webencodings==0.6.1 \
    && python -m pip check \
    && ln -s /opt/python/bin/cairosvg /usr/local/bin/cairosvg \
    && chown -R root:root /usr/local

# Google Chrome 158.0.8127.88, the browser v1.1's task card names (15 v1.1 configurations used
# it, mostly headless, to screenshot their SVG), from Google's apt pool (the .deb is kept in
# assets/ and checked against the SHA256 the repository's index gives). Google's repository
# entry and daily update job are removed. /opt/google/chrome/chrome becomes chrome/chrome, a
# launcher that runs the binary (renamed chrome-bin) with the flags a container needs, so every
# way of starting Chrome gets them; Chrome never uses its setuid sandbox helper here, so
# chrome-sandbox loses its setuid bit. The managed policy turns off the warning bar of
# --no-sandbox, sign-in, sync, metrics, the default-browser check and promotions.
COPY --chmod=0755 chrome/chrome /tmp/chrome-launcher
# COPY --chmod would create the missing parents without the x bit on newer BuildKit.
RUN install -d -m 0755 -o root -g root /etc/opt/chrome/policies/managed
COPY --chmod=0644 chrome/policies.json /etc/opt/chrome/policies/managed/ale.json
COPY assets/chrome/google-chrome-stable_158.0.8127.88-1_amd64.deb /tmp/chrome.deb
RUN echo "a656b2db00a8cb7f13a1d754f6aad91f84014906452c6dfb7f3ead93035da03b  /tmp/chrome.deb" | sha256sum -c - \
    && apt-get update \
    && apt-get install -y --no-install-recommends /tmp/chrome.deb \
    && rm -rf /var/lib/apt/lists/* /tmp/chrome.deb \
    && rm -f /etc/apt/sources.list.d/google-chrome.sources /etc/apt/sources.list.d/google-chrome.list \
        /etc/cron.daily/google-chrome \
    && mv /opt/google/chrome/chrome /opt/google/chrome/chrome-bin \
    && mv /tmp/chrome-launcher /opt/google/chrome/chrome \
    && chmod 0755 /opt/google/chrome/chrome-sandbox

# The machine has 4 CPUs as a quota, so the host's cores stay visible: OMP_NUM_THREADS also
# makes GNU nproc report 4.
ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4

# The v1.1 task directory: input/ from the v1.1 data release, byte for byte (the VCF keeps its
# plain-gzip stream, header and record order), and an empty output/. v1.1's software/
# (a launcher for the online UCSC browser) and its encrypted reference.7z are left out. Owned by
# the agent, directories 0755 and files 0644, every entry with the one timestamp v1.1's VM
# showed for the inputs (2026-05-23 11:25 UTC).
ARG BASE=/media/user/data/agenthle/life_sciences/tp53_locus_variant_histone_browser_svg/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
RUN chmod -R u=rwX,go=rX ${BASE} \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/life_sciences \
        /media/user/data/agenthle/life_sciences/tp53_locus_variant_histone_browser_svg ${BASE} \
    && find ${BASE} -exec touch -h -d @1779535500 {} +

# Build check, as the agent with a scratch HOME and without touching /home/user: every tool's
# version, the BigWig window read three ways (pyBigWig, bigWigToBedGraph, bigWigSummary), the VCF
# read with bcftools, and an SVG rendered by Chrome (headless), rsvg-convert, CairoSVG and
# ImageMagick; the inputs share one timestamp.
COPY smoke_test.sh /tmp/smoke_test.sh
RUN smoke=$(mktemp -d /tmp/tp53-smoke.XXXXXX) && chown user:user "$smoke" \
    && runuser -u user -- env HOME="$smoke" TMPDIR="$smoke" bash /tmp/smoke_test.sh ${BASE} "$smoke" \
    && rm -rf "$smoke" /tmp/smoke_test.sh \
    && test -z "$(find /home/user ! -user user)"
