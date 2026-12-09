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

# The v1.1 task directory, owned by the agent, every entry with one fixed modification time (so
# a rewritten input does not stand out by its date): input/ holds the broken project with its local
# libraries and the two datasheets; software/open_kicad.sh replaces v1.1's OpenKiCad.bat and opens
# the input project in KiCad.
ARG BASE=/media/user/data/agenthle/engineering/kicad_navswitch_library_integration_release_002/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN install -d -o user -g user ${BASE}/output \
    && chmod 0755 ${BASE}/software/open_kicad.sh \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/engineering \
        /media/user/data/agenthle/engineering/kicad_navswitch_library_integration_release_002 ${BASE} \
        ${BASE}/software \
    && find ${BASE} -exec touch -h -d @1767225600 {} + \
    && test "$(find ${BASE} -printf '%T@\n' | sort -u)" = 1767225600.0000000000

# Smoke test, as the agent with a scratch HOME: kicad-cli runs ERC, DRC and every export the
# instruction asks for on a copy of the input project, pcbnew loads its board, and the PDF readers
# open a datasheet.
USER user
RUN export HOME=/tmp/smoke \
    && mkdir -p $HOME/.config/kicad && cp -r /home/user/.config/kicad/10.0 $HOME/.config/kicad/ \
    && cp -r ${BASE}/input/project $HOME/p && cd $HOME/p \
    && kicad-cli sch erc --format json -o erc.json SparkFun_Qwiic_Navigation.kicad_sch \
    && kicad-cli pcb drc --format json --refill-zones --schematic-parity -o drc.json \
        SparkFun_Qwiic_Navigation.kicad_pcb \
    && kicad-cli sch export netlist -o project.net SparkFun_Qwiic_Navigation.kicad_sch \
    && kicad-cli pcb export gerbers -o gerbers/ SparkFun_Qwiic_Navigation.kicad_pcb \
    && kicad-cli pcb export drill -o drill/ SparkFun_Qwiic_Navigation.kicad_pcb \
    && kicad-cli pcb export pos --format csv -o placements.csv SparkFun_Qwiic_Navigation.kicad_pcb \
    && kicad-cli pcb export ipc2581 -o board.xml SparkFun_Qwiic_Navigation.kicad_pcb \
    && kicad-cli pcb export ipcd356 -o board.d356 SparkFun_Qwiic_Navigation.kicad_pcb \
    && test -s erc.json && test -s drc.json && test -s project.net && test -s board.xml \
    && test -s board.d356 && test -s placements.csv && ls gerbers/*.gbrjob drill/*.drl \
    && /usr/bin/python3 -c "import pcbnew; b = pcbnew.LoadBoard('SparkFun_Qwiic_Navigation.kicad_pcb'); \
assert b.FindFootprintByReference('J1') is not None" \
    && python -c "import fitz, pypdf; assert fitz.open('${BASE}/input/datasheets/pca9554.pdf').page_count > 5; \
assert len(pypdf.PdfReader('${BASE}/input/datasheets/pca9554.pdf').pages) > 5" \
    && pdftotext ${BASE}/input/datasheets/pca9554.pdf - | grep -q PCA9554 \
    && rm -rf $HOME \
    && test -z "$(find /home/user ! -user user)"
USER root
