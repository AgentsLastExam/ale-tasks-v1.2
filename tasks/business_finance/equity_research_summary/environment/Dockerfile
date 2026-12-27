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

# Libraries v1.1 runs used to build the workbook and read the Yahoo pages: XlsxWriter (13
# full-score runs built with it; v1.1's machine had 3.2.9), lxml and Beautiful Soup (installed
# or used by v1.1 runs to parse the pages; bs4 4.15.0 with soupsieve 3.0.4 as they installed
# it), PyMuPDF (3 runs checked the PDF export with it). Pillow is the base image's.
RUN python -m pip install --no-cache-dir \
        XlsxWriter==3.2.9 lxml==6.0.2 beautifulsoup4==4.15.0 soupsieve==3.0.4 \
        typing-extensions==4.15.0 pymupdf==1.28.2

# LibreOffice Calc 7.3.7 (Ubuntu 22.04's) with its GTK 3 front end, the PDF export, and
# Python-UNO: Ubuntu's python3-uno belongs to the system interpreter /usr/bin/python3 (3.10),
# the one exception to the single /opt/python rule, which the instruction states (7 v1.1 runs
# drove Calc through UNO). Carlito is metric-compatible with Calibri, Liberation (in the base)
# with Arial and Times. Not pinned: Ubuntu's update pocket keeps only its latest release.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libreoffice-calc libreoffice-gtk3 python3-uno libreoffice-script-provider-python \
        fonts-crosextra-carlito \
    && rm -rf /var/lib/apt/lists/*

# Firefox ESR 153.7.0, the browser for the saved Yahoo pages (v1.1's task card lists Chrome;
# Ubuntu 22.04 ships browsers only as snaps, which do not run in a container). Mozilla's release
# tarball, checked against its SHA256SUMS; a policy turns off updates, the first-run pages and
# the default-browser check, and it is the agent's handler for HTML files and links.
# firefox/ale-offline.js sets default preferences (not locked): JavaScript off, since the saved
# pages' scripts only fetch from Yahoo's servers and, failing offline, raise a "problem loading the
# page" confirm() whose Cancel reloads the page into the same dialog (the values are in the HTML);
# the content-process fork server off, which cannot start tabs under the container's seccomp
# profile (every tab crashed); and firefox/ale-offline.cfg as Firefox's startup configuration. That
# registers a user style sheet for local files standing in for Yahoo's missing stylesheets: inline
# SVG icons capped at 24 px (unstyled, each filled the window width) and the site menus and market
# strip outside <main> hidden, so the pages are 8,411 and 5,224 px tall instead of 83,762 and
# 69,366, with the quote and statistics tables within the first 1,700 px.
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
COPY --chmod=0644 firefox/ale-offline.cfg /opt/firefox/ale-offline.cfg

# The agent's profiles. LibreOffice: first run done, tip of the day off, what's-new notice seen
# for 7.3, and autorecovery off, so no Document Recovery dialog follows a killed soffice (the
# env-gui-check case shows each dialog with a fresh profile and none with this one). Firefox is
# the default for HTML.
RUN install -d -o user -g user /home/user/.config /home/user/.config/libreoffice \
        /home/user/.config/libreoffice/4 /home/user/.config/libreoffice/4/user \
    && printf '%s\n' '<?xml version="1.0" encoding="UTF-8"?>' \
        '<oor:items xmlns:oor="http://openoffice.org/2001/registry" xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">' \
        '<item oor:path="/org.openoffice.Office.Common/Misc"><prop oor:name="FirstRun" oor:op="fuse"><value>false</value></prop></item>' \
        '<item oor:path="/org.openoffice.Office.Common/Misc"><prop oor:name="ShowTipOfTheDay" oor:op="fuse"><value>false</value></prop></item>' \
        '<item oor:path="/org.openoffice.Setup/Product"><prop oor:name="ooSetupLastVersion" oor:op="fuse"><value>7.3</value></prop></item>' \
        '<item oor:path="/org.openoffice.Office.Recovery/RecoveryInfo"><prop oor:name="Enabled" oor:op="fuse"><value>false</value></prop></item>' \
        '<item oor:path="/org.openoffice.Office.Recovery/AutoSave"><prop oor:name="Enabled" oor:op="fuse"><value>false</value></prop></item>' \
        '</oor:items>' > /home/user/.config/libreoffice/4/user/registrymodifications.xcu \
    && printf '%s\n' '[Default Applications]' 'text/html=firefox.desktop' \
        'application/xhtml+xml=firefox.desktop' 'x-scheme-handler/http=firefox.desktop' \
        'x-scheme-handler/https=firefox.desktop' > /home/user/.config/mimeapps.list \
    && chown user:user /home/user/.config/libreoffice/4/user/registrymodifications.xcu \
        /home/user/.config/mimeapps.list

ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4

# The v1.1 task directory: input/ from the v1.1 data release, the Yahoo Finance pages a v1.1 run
# saved on 2026-10-27 (environment/assets/yahoo_snapshot, byte for byte) and this rebuild's
# corrections (overrides/): instruction.md names the staged pages instead of live Yahoo and
# source_urls.txt, and LibreOffice instead of software/launch_calc.bat; yahoo_snapshot/README.txt
# says what the pages are. source_urls.txt (the live URLs and SEC EDGAR, which the instruction
# says not to use) and software/ (a Windows launcher that installed LibreOffice with winget) are
# left out; output/ is empty.
ARG BASE=/media/user/data/agenthle/business_finance/equity_research_summary/tsla_fy2023
COPY --chown=user:user assets/tsla_fy2023/input/ ${BASE}/input/
COPY --chown=user:user assets/yahoo_snapshot/ ${BASE}/input/yahoo_snapshot/
COPY --chown=user:user overrides/ ${BASE}/
RUN rm ${BASE}/input/source_urls.txt \
    && install -d -o user -g user ${BASE}/output \
    && chmod -R u+rwX,go+rX,go-w ${BASE} \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/business_finance \
        /media/user/data/agenthle/business_finance/equity_research_summary

# Smoke test, as the agent with a scratch HOME: LibreOffice converts and exports a workbook,
# /usr/bin/python3 builds one through Python-UNO, the Python libraries read the pages and the
# workbook, and Firefox renders the saved quote page with no network; the build fails otherwise.
# The desktop applications are checked on the desktop by the env-gui-check calibration case.
COPY --chmod=0755 smoke.sh /tmp/smoke.sh
RUN su user -s /bin/bash -c "/tmp/smoke.sh ${BASE}" && rm /tmp/smoke.sh \
    && test -z "$(find /home/user ! -user user)"
