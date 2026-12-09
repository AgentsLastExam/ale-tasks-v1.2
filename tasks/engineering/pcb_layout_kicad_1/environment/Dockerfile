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

# ---- KiCad 10.0.8: identical in both KiCad Tasks (kicad_navswitch_library_integration_release_002
# and pcb_layout_kicad_1), so Docker builds it once ----
# KiCad 10.0.8 with its symbol, footprint and template libraries (no 3D models) from the KiCad
# project's Ubuntu 22.04 PPA (ppa:kicad/kicad-10.0-releases), with the PPA's builds of wxWidgets
# 3.2, wxPython 4.2, OpenCASCADE 7.6 and ngspice that it needs. The PPA serves only its newest
# build (10.0.0's files are gone from it), so these 18 packages are kept in assets/kicad-10.0.8 and
# checked against SHA256SUMS; their other dependencies come from Ubuntu 22.04. KiCad's Python module
# pcbnew is built for Ubuntu's /usr/bin/python3 (3.10), which also gets NumPy 1.21.5 from wxPython.
RUN --mount=type=bind,source=assets/kicad-10.0.8,target=/tmp/kicad-10.0.8 \
    cd /tmp/kicad-10.0.8 \
    && sha256sum --check --strict --quiet SHA256SUMS \
    && apt-get update \
    && apt-get install -y --no-install-recommends ./*.deb \
    && rm -rf /var/lib/apt/lists/* \
    && test "$(HOME=/tmp/kicad-check kicad-cli version)" = 10.0.8 \
    && HOME=/tmp/kicad-check /usr/bin/python3 -c "import pcbnew; assert pcbnew.Version() == '10.0.8'" \
    && rm -rf /tmp/kicad-check

# The agent's KiCad settings as KiCad's first start leaves them when its setup wizard is taken with
# its defaults (kicad-config/: kicad_common.json and design-block-lib-table as 10.0.8's wizard wrote
# them, and the default global symbol and footprint library tables), so KiCad starts without the
# wizard. kicad_advanced holds KiCad's zone filler, DRC and router to the Sandbox's 4 CPUs: by
# default they start a thread per Host CPU.
COPY --chown=user:user kicad-config/ /home/user/.config/kicad/10.0/
RUN chown user:user /home/user/.config/kicad /home/user/.config/kicad/10.0 \
    && install -o user -g user -m 0644 /usr/share/kicad/template/sym-lib-table \
        /usr/share/kicad/template/fp-lib-table /home/user/.config/kicad/10.0/ \
    && printf 'MaximumThreads=4\n' > /home/user/.config/kicad/10.0/kicad_advanced \
    && chown user:user /home/user/.config/kicad/10.0/kicad_advanced \
    && chmod 0644 /home/user/.config/kicad/10.0/kicad_common.json \
        /home/user/.config/kicad/10.0/design-block-lib-table

# PDF readers for datasheets and drawings: PyMuPDF and pypdf (poppler's pdftotext is a common tool).
RUN python -m pip install --no-cache-dir pymupdf==1.28.2 pypdf==6.21.4
# ---- end of KiCad 10.0.8 ----

# The normal routes of v1.1's runs, which downloaded what they lacked: Freerouting, the autorouter
# 13 runs fetched and 9 full-score runs used, as its 1.9.0 and 2.1.0 releases in /opt/freerouting,
# with Eclipse Temurin's Java 21 JRE (21.0.10, the Java v1.1's VM had) in /opt/java, linked into
# /usr/local/bin as java; and SciPy for KiCad's Python, which the self-written routers imported
# (Ubuntu's 1.8.0, built for that Python's NumPy 1.21.5).
ARG JRE_URL=https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.10%2B7/OpenJDK21U-jre_x64_linux_hotspot_21.0.10_7.tar.gz
ARG JRE_SHA256=991be6ac6725e76109ecbd131d658f992dcbeacba3a8b4b6650302c8012b52fb
ARG FREEROUTING_URL=https://github.com/freerouting/freerouting/releases/download
ARG FREEROUTING_190_SHA256=9084a4888937a7f31f857ecc12aa7a37407f51160e4d2892dff9c9bb47ae3102
ARG FREEROUTING_210_SHA256=2c07d58f75dac03782664081e7a58b41c25400d871a9fcf166a2ea6fe60d5def
RUN curl -fsSL --retry 5 -o /tmp/jre.tar.gz "$JRE_URL" \
    && echo "$JRE_SHA256  /tmp/jre.tar.gz" | sha256sum -c - \
    && mkdir -p /opt/java && tar -xzf /tmp/jre.tar.gz -C /opt/java --strip-components=1 \
    && rm /tmp/jre.tar.gz \
    && ln -s /opt/java/bin/java /usr/local/bin/java \
    && mkdir -p /opt/freerouting \
    && curl -fsSL --retry 5 -o /opt/freerouting/freerouting-1.9.0.jar \
        "$FREEROUTING_URL/v1.9.0/freerouting-1.9.0.jar" \
    && curl -fsSL --retry 5 -o /opt/freerouting/freerouting-2.1.0.jar \
        "$FREEROUTING_URL/v2.1.0/freerouting-2.1.0.jar" \
    && echo "$FREEROUTING_190_SHA256  /opt/freerouting/freerouting-1.9.0.jar" | sha256sum -c - \
    && echo "$FREEROUTING_210_SHA256  /opt/freerouting/freerouting-2.1.0.jar" | sha256sum -c - \
    && chown -R root:root /opt/java /opt/freerouting \
    && chmod -R u+rwX,go+rX,go-w /opt/java /opt/freerouting \
    && apt-get update \
    && apt-get install -y --no-install-recommends python3-scipy=1.8.0-1exp2ubuntu1 \
    && rm -rf /var/lib/apt/lists/*

# The v1.1 task directory, owned by the agent, every entry with one fixed modification time (so
# a rewritten input does not stand out by its date): input/ holds the schematic; software/open_kicad.sh
# replaces v1.1's OpenKiCad.bat and starts KiCad with its arguments.
ARG BASE=/media/user/data/agenthle/engineering/pcb_layout_kicad_1/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN install -d -o user -g user ${BASE}/output \
    && chmod 0755 ${BASE}/software/open_kicad.sh \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/engineering \
        /media/user/data/agenthle/engineering/pcb_layout_kicad_1 ${BASE} ${BASE}/software \
    && find ${BASE} -exec touch -h -d @1767225600 {} + \
    && test "$(find ${BASE} -printf '%T@\n' | sort -u)" = 1767225600.0000000000

# Smoke test, as the agent with a scratch HOME: pcbnew builds a board from the schematic's
# footprints (each one loads from the standard libraries) and kicad-cli checks it against the
# schematic; Java 21 runs and both Freerouting jars name their main class (a case routes a board
# with Freerouting on the desktop); KiCad's Python imports NumPy and SciPy; the PDF readers import.
USER user
RUN export HOME=/tmp/smoke \
    && mkdir -p $HOME/.config/kicad && cp -r /home/user/.config/kicad/10.0 $HOME/.config/kicad/ \
    && mkdir $HOME/p && cp ${BASE}/input/mini_encabulator.kicad_sch $HOME/p/ && cd $HOME/p \
    && kicad-cli sch export netlist --format kicadxml -o net.xml mini_encabulator.kicad_sch \
    && /usr/bin/python3 -c "import re, pcbnew, numpy, scipy.sparse.csgraph; \
fps = re.findall(r'<footprint>([^<]+)</footprint>', open('net.xml').read()); assert len(fps) == 17, fps; \
b = pcbnew.NewBoard('mini_encabulator.kicad_pcb'); \
[b.Add(pcbnew.FootprintLoad('/usr/share/kicad/footprints/%s.pretty' % f.split(':')[0], f.split(':')[1])) for f in fps]; \
assert len(b.GetFootprints()) == 17; pcbnew.SaveBoard('mini_encabulator.kicad_pcb', b)" \
    && kicad-cli pcb drc --format json --refill-zones --schematic-parity -o drc.json mini_encabulator.kicad_pcb \
    && test -s drc.json \
    && java -version 2>&1 | grep -q '"21.0.10"' \
    && unzip -p /opt/freerouting/freerouting-1.9.0.jar META-INF/MANIFEST.MF | grep -q '^Main-Class: ' \
    && unzip -p /opt/freerouting/freerouting-2.1.0.jar META-INF/MANIFEST.MF | grep -q '^Main-Class: ' \
    && python -c "import fitz, pypdf" \
    && rm -rf $HOME \
    && test -z "$(find /home/user ! -user user)"
USER root
