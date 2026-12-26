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

# The packages v1.1's runs used from the VM's Python 3.12, at v1.1's versions: python-pptx
# (33 of 34 runs), Pillow, lxml, PyMuPDF (rasterising the SVG logo, reading the brand guide)
# and XlsxWriter (python-pptx's chart workbooks). Their command-line tools (pymupdf, f2py,
# fonttools, ...) live in /opt/python/bin, which is not on the agent's PATH: each one that
# /usr/local/bin does not already have is linked there.
RUN python -m pip install --no-cache-dir \
        python-pptx==1.0.2 pillow==12.2.0 lxml==6.0.2 XlsxWriter==3.2.9 PyMuPDF==1.27.2.2 \
        opencv-python-headless==5.0.0.93 \
    && python -m pip check \
    && for f in /opt/python/bin/*; do n=$(basename "$f"); [ -e "/usr/local/bin/$n" ] || ln -s "$f" "/usr/local/bin/$n"; done \
    && chown -R root:root /usr/local

# LibreOffice 25.2.7.2, v1.1's version, from The Document Foundation's Linux packages, in
# /opt/libreoffice25.2 with its own Python 3 and UNO (program/python). `soffice`, `libreoffice`
# (both program/soffice) and `simpress` go on PATH; the menu package adds the desktop launchers
# and `libreoffice25.2`. The online-update and KDE packages are left out.
ARG LO_URL=https://downloadarchive.documentfoundation.org/libreoffice/old/25.2.7.2/deb/x86_64/LibreOffice_25.2.7.2_Linux_x86-64_deb.tar.gz
ARG LO_SHA256=3f6a85c57d2d16a222b219b5eb42aacda82fa8ce9590c90e2f9b649c6e3d1581
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libxinerama1=2:1.1.4-3 libglu1-mesa=9.0.2-1 libdbus-glib-1-2=0.112-2build1 libcups2 \
    && rm -rf /var/lib/apt/lists/* \
    && curl -fsSL --retry 5 -o /tmp/lo.tgz "$LO_URL" \
    && echo "$LO_SHA256  /tmp/lo.tgz" | sha256sum -c - \
    && mkdir /tmp/lo && tar -xzf /tmp/lo.tgz -C /tmp/lo --strip-components=1 \
    && rm /tmp/lo/DEBS/*onlineupdate* /tmp/lo/DEBS/*kde-integration* \
    && dpkg -i /tmp/lo/DEBS/*.deb \
    && rm -rf /tmp/lo /tmp/lo.tgz \
    && ln -sf /opt/libreoffice25.2/program/soffice /usr/local/bin/soffice \
    && ln -sf /opt/libreoffice25.2/program/soffice /usr/local/bin/libreoffice \
    && ln -sf /opt/libreoffice25.2/program/simpress /usr/local/bin/simpress \
    && chown -R root:root /usr/local

# Fonts: Georgia and Arial, which the brand guide names (Microsoft's core fonts), Carlito and
# Caladea, metric-compatible with Calibri and Cambria, Noto Sans and Serif, and Liberation 2;
# DejaVu, which the logo SVG names, and Liberation come with the base. v1.1's Windows VM had
# Georgia, Arial, Calibri, Cambria, Segoe UI, DejaVu, Noto and Liberation.
RUN echo 'ttf-mscorefonts-installer msttcorefonts/accepted-mscorefonts-eula select true' | debconf-set-selections \
    && apt-get update \
    && apt-get install -y --no-install-recommends ttf-mscorefonts-installer=3.8ubuntu2 \
        fonts-crosextra-carlito=20130920-1.1 fonts-crosextra-caladea=20130214-2.1 \
        fonts-noto-core=20201225-1build1 fonts-liberation2=2.1.5-1 \
    && rm -rf /var/lib/apt/lists/* \
    && fc-cache -f \
    && for f in Georgia Arial Carlito Caladea "Noto Sans" "Noto Serif" "DejaVu Sans" "Liberation Sans"; do \
         fc-list : family | grep -qx "$f" || { echo "font $f missing" >&2; exit 1; }; done

# Numerical libraries use the 4 CPUs the Task declares, not the Host's cores.
ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4

# The verifier runs on this image and renders the submitted deck with LibreOffice as this
# account (tests/isolation.py).
RUN useradd --system --user-group --no-create-home --home-dir /nonexistent \
        --shell /usr/sbin/nologin renderer

# LibreOffice's start dialogs as their own "don't show again" boxes leave them: no tip of the
# day, no template picker when Impress starts, no What's New bar (the profile already ran this
# version).
COPY --chown=user:user registrymodifications.xcu /home/user/.config/libreoffice/4/user/registrymodifications.xcu

# The v1.1 task directory: input/ from the v1.1 data release with the edit request, brief and
# output contract corrected (overrides/), an empty output/. v1.1's software/ (a PowerPoint
# launcher for a program the VM did not have, and its README) is left out. Owned by the agent;
# directories 0755, files 0644, every input file with one modification time.
ARG BASE=/media/user/data/agenthle/business_finance/saas_onepager_brand_refresh_instance_1/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/business_finance \
        /media/user/data/agenthle/business_finance/saas_onepager_brand_refresh_instance_1 ${BASE} \
    && chmod 0755 /media/user /media/user/data /media/user/data/agenthle \
        /media/user/data/agenthle/business_finance \
        /media/user/data/agenthle/business_finance/saas_onepager_brand_refresh_instance_1 \
    && find ${BASE} -type d -exec chmod 0755 {} + \
    && find ${BASE} -type f -exec chmod 0644 {} + \
    && find ${BASE}/input -exec touch -h -d @1776470400 {} + \
    && test "$(find ${BASE}/input -newermt @1776470400 -o ! -newermt @1776470399 | wc -l)" = 0

COPY smoke_test.sh /tmp/smoke_test.sh
RUN smoke=$(mktemp -d) && chown user:user "$smoke" \
    && runuser -u user -- env HOME="$smoke" bash /tmp/smoke_test.sh ${BASE} \
    && rm -rf "$smoke" /tmp/smoke_test.sh \
    && test -z "$(find /home/user ! -user user)"
