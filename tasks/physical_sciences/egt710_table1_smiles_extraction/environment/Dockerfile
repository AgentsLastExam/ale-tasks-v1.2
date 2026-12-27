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

# The chemistry and PDF packages the normal route uses, at the versions v1.1 agents fetched over
# the network for this Task (17 of its 34 configurations installed RDKit; PyMuPDF and poppler were
# the renderers of the successful runs). The same layer as the sibling Task
# physical_sciences/lenacapavir_sar_table2_extraction, so Docker builds it once for both.
RUN python -m pip install --no-cache-dir \
        rdkit==2026.9.1 pymupdf==1.28.2 pillow==13.0.0

# The packages' command-line tools live in /opt/python/bin, which is not on the agent's PATH;
# link each one that /usr/local/bin does not already have.
RUN for f in /opt/python/bin/*; do n=$(basename "$f"); [ -e "/usr/local/bin/$n" ] || ln -s "$f" "/usr/local/bin/$n"; done \
    && chown -R root:root /usr/local

# Firefox ESR 153.7.0, the browser for the structure editor (v1.1's task card lists Chrome;
# Ubuntu 22.04 ships browsers only as snaps, which do not run in a container). Mozilla's release
# tarball, checked against its SHA256SUMS; a policy turns off updates, the first-run pages and
# the default-browser check, and it is the agent's handler for HTML files and links.
ARG FIREFOX=153.7.0esr
ARG FIREFOX_SHA256=7d2eb92ca3a7b2a83de092eb9b94c853980214de2fbfdccb2ac39d61c593c5a5
RUN apt-get update \
    && apt-get install -y --no-install-recommends libasound2 libdbus-glib-1-2 libx11-xcb1 libpci3 \
    && rm -rf /var/lib/apt/lists/* \
    && curl -fsSLo /tmp/firefox.tar.xz \
        "https://ftp.mozilla.org/pub/firefox/releases/${FIREFOX}/linux-x86_64/en-US/firefox-${FIREFOX}.tar.xz" \
    && echo "${FIREFOX_SHA256}  /tmp/firefox.tar.xz" | sha256sum -c - \
    && tar -xJf /tmp/firefox.tar.xz -C /opt && rm /tmp/firefox.tar.xz \
    && ln -s /opt/firefox/firefox /usr/local/bin/firefox \
    && mkdir -p /opt/firefox/distribution \
    && printf '%s\n' '{"policies": {' \
        '  "DisableAppUpdate": true, "DontCheckDefaultBrowser": true, "DisableTelemetry": true,' \
        '  "DisableFirefoxStudies": true, "OverrideFirstRunPage": "", "OverridePostUpdatePage": "",' \
        '  "UserMessaging": {"SkipOnboarding": true, "WhatsNew": false, "ExtensionRecommendations": false,' \
        '                    "FeatureRecommendations": false, "MoreFromMozilla": false},' \
        '  "Preferences": {"datareporting.policy.dataSubmissionPolicyBypassNotification":' \
        '                  {"Value": true, "Status": "locked"}}' \
        '}}' > /opt/firefox/distribution/policies.json \
    && printf '%s\n' '[Desktop Entry]' 'Type=Application' 'Name=Firefox' 'GenericName=Web Browser' \
        'Exec=/opt/firefox/firefox %u' 'Icon=/opt/firefox/browser/chrome/icons/default/default128.png' \
        'Terminal=false' 'Categories=Network;WebBrowser;' \
        'MimeType=text/html;application/xhtml+xml;x-scheme-handler/http;x-scheme-handler/https;' \
        > /usr/share/applications/firefox.desktop \
    && chown -R root:root /opt/firefox \
    && /opt/firefox/firefox --version
COPY --chmod=0644 firefox/ale-offline.js /opt/firefox/defaults/pref/ale-offline.js

# xclip and xsel, the clipboard from a terminal: v1.1 runs moved SMILES between their shell and the
# web checker with PowerShell's Set-Clipboard and Get-Clipboard, clip.exe and pyperclip.
RUN apt-get update \
    && apt-get install -y --no-install-recommends xclip xsel \
    && rm -rf /var/lib/apt/lists/*

# Ketcher 3.18.0, EPAM's standalone build, served from this machine. v1.1's software/ held one
# 111-byte shortcut to ChemInfo's hosted SMILES generator and checker, so its "mandated" tool
# needed the internet, where this paper's own Supporting Information publishes the answer
# structures. Mirroring that page offline was tried first (its 89 files load without a single 404,
# but the checker itself could not be shown to render and validate without the CDN, and nothing
# bounds the files a different click would ask for), so the Task now carries a structure editor
# that is offline by construction: one archive, no CDN, the build the sibling Task
# physical_sciences/ketcher_smiles_reproduction serves. The app is read-only to the agent.
COPY assets/softwares/ketcher_standalone_3_18_0/ketcher-standalone-3.18.0.zip /tmp/ketcher.zip
# A COPY --chmod creates missing parent directories with the file's mode on newer BuildKit
# (drw-r--r--, so the agent could not reach the server script): /opt/ketcher is made first.
RUN install -d -m 0755 -o root -g root /opt/ketcher
COPY --chmod=0644 serve_checker.py /opt/ketcher/serve_checker.py
RUN install -d /opt/ketcher/app \
    && unzip -q /tmp/ketcher.zip -d /opt/ketcher/app && rm /tmp/ketcher.zip \
    && test -f /opt/ketcher/app/index.html \
    && chown -R root:root /opt/ketcher \
    && printf '%s\n' '[Desktop Entry]' 'Type=Application' 'Name=Structure editor server' \
        'Exec=/usr/local/bin/python /opt/ketcher/serve_checker.py' 'Terminal=false' \
        'NoDisplay=true' 'X-GNOME-Autostart-enabled=true' \
        > /etc/xdg/autostart/ketcher-server.desktop

# Firefox is the agent's handler for HTML and links.
RUN install -d -o user -g user /home/user/.config \
    && printf '%s\n' '[Default Applications]' 'text/html=firefox.desktop' \
        'application/xhtml+xml=firefox.desktop' 'x-scheme-handler/http=firefox.desktop' \
        'x-scheme-handler/https=firefox.desktop' > /home/user/.config/mimeapps.list \
    && chown user:user /home/user/.config/mimeapps.list

# The container reports the Host's 128 CPUs to os.cpu_count(), so the thread pools that NumPy's
# BLAS, SciPy and RDKit start are held to the 4 CPUs of v1.1's c4-standard-4.
ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4

# The v1.1 task directory, owned by the agent: input/ holds the staged manuscript, byte for byte
# from the v1.1 data release, and software/ the launcher for the editor. v1.1's ChemInfo.url and
# its encrypted reference archive are left out.
ARG BASE=/media/user/data/agenthle/physical_sciences/egt710_table1_smiles_extraction/table1
COPY --chown=user:user assets/table1/ ${BASE}/
RUN install -d -m 0755 -o user -g user ${BASE}/software
COPY --chown=user:user --chmod=0755 open_checker.sh ${BASE}/software/open_checker.sh
# Directories 0755, files 0644 and the launcher 0755, as environment.md §4 sets them (the release
# unpacks as 0775/0664).
RUN install -d -o user -g user ${BASE}/output \
    && find ${BASE} -type d -exec chmod 0755 {} + \
    && find ${BASE} -type f -exec chmod 0644 {} + \
    && chmod 0755 ${BASE}/software/open_checker.sh \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/physical_sciences \
        /media/user/data/agenthle/physical_sciences/egt710_table1_smiles_extraction

# Smoke test, as the agent: the chemistry and PDF stack works, poppler renders page 3 of the
# staged paper, the page carries Table 1's caption, and the editor's server answers on 127.0.0.1
# with Ketcher's own index.html and its WebAssembly module.
USER user
RUN test "$(stat -c %a ${BASE}/input)" = 755 \
    && test "$(stat -c %a ${BASE}/input/source_paper.pdf)" = 644 \
    && python -c "from rdkit import Chem; \
m = Chem.MolFromSmiles('O=c2[nH]c1ccc(C(F)(F)F)cc1c(=O)n2c3cncc4ccccc34'); \
assert Chem.MolToInchiKey(m) == 'NQSBAHWUQJOCAW-UHFFFAOYSA-N'; \
import pymupdf, PIL.Image, numpy, scipy, pandas, matplotlib; \
d = pymupdf.open('${BASE}/input/source_paper.pdf'); assert d.page_count == 19; \
assert 'Optimization of Screening Hit' in d[2].get_text()" \
    && cd /tmp && pdftoppm -f 3 -l 3 -r 72 -png "${BASE}/input/source_paper.pdf" smoke \
    && python -c "import PIL.Image; assert PIL.Image.open('/tmp/smoke-03.png').size[0] > 400" \
    && rm -f /tmp/smoke-03.png \
    && (python /opt/ketcher/serve_checker.py > /tmp/ketcher.log 2>&1 & echo $! > /tmp/ketcher.pid) \
    && for i in $(seq 30); do curl -fsS --max-time 2 http://127.0.0.1:8089/index.html > /tmp/index.html && break || sleep 1; done \
    && grep -qi 'ketcher' /tmp/index.html \
    && js=$(cd /opt/ketcher/app && find . -name '*.js' -printf '%s %P\n' | sort -n | tail -1 | cut -d' ' -f2) \
    && curl -fsS --max-time 30 -o /tmp/ketcher.js -w '%{content_type}' "http://127.0.0.1:8089/$js" \
        | grep -q 'javascript' \
    && cmp -s /tmp/ketcher.js "/opt/ketcher/app/$js" \
    && kill "$(cat /tmp/ketcher.pid)" \
    && rm -f /tmp/index.html /tmp/ketcher.pid /tmp/ketcher.log /tmp/ketcher.js \
    && python -m pip check
USER root
