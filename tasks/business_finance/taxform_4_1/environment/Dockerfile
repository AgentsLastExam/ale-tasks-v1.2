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

# The packages' command-line tools live in /opt/python/bin, which is not on the agent's PATH;
# link each one that /usr/local/bin does not already have.
RUN for f in /opt/python/bin/*; do n=$(basename "$f"); [ -e "/usr/local/bin/$n" ] || ln -s "$f" "/usr/local/bin/$n"; done \
    && chown -R root:root /usr/local

# Google Chrome 158.0.8127.88, the browser the Task names (v1.1's Windows machine had Chrome 155
# and 156, its task card 149), from Google's apt pool, checked against the SHA256 the repository's
# index gives. Google's repository entry and daily update job are removed. /opt/google/chrome/chrome
# becomes chrome/chrome, a launcher that runs the binary (renamed chrome-bin) with the flags a
# container needs, so every way of starting Chrome gets them; see that file. Chrome never uses its
# setuid sandbox helper here, so chrome-sandbox loses its setuid bit. The managed policy
# hides the warning bar of --no-sandbox, turns off sign-in, sync, metrics, the default-browser
# check, promotions, translation and the autofill and password prompts, and saves downloads to
# /home/user/Downloads without asking, also when a page saves several files.
ARG CHROME_VERSION=158.0.8127.88-1
ARG CHROME_SHA256=a656b2db00a8cb7f13a1d754f6aad91f84014906452c6dfb7f3ead93035da03b
COPY --chmod=0755 chrome/chrome /tmp/chrome-launcher
# The policy directories exist before the COPY: newer BuildKit gives the parents a COPY --chmod
# creates the file mode (0644, not traversable), older BuildKit 0755.
RUN install -d -m 0755 /etc/opt/chrome /etc/opt/chrome/policies /etc/opt/chrome/policies/managed
COPY --chmod=0644 chrome/policies.json /etc/opt/chrome/policies/managed/ale.json
RUN curl -fsSLo /tmp/chrome.deb \
        "https://dl.google.com/linux/chrome/deb/pool/main/g/google-chrome-stable/google-chrome-stable_${CHROME_VERSION}_amd64.deb" \
    && echo "${CHROME_SHA256}  /tmp/chrome.deb" | sha256sum -c - \
    && apt-get update \
    && apt-get install -y --no-install-recommends /tmp/chrome.deb \
    && rm -rf /var/lib/apt/lists/* /tmp/chrome.deb \
    && rm -f /etc/apt/sources.list.d/google-chrome.sources /etc/apt/sources.list.d/google-chrome.list \
        /etc/cron.daily/google-chrome \
    && mv /opt/google/chrome/chrome /opt/google/chrome/chrome-bin \
    && mv /tmp/chrome-launcher /opt/google/chrome/chrome \
    && chmod 0755 /opt/google/chrome/chrome-sandbox \
    && HOME=/tmp/chrome-version google-chrome --version && rm -rf /tmp/chrome-version

# netstat and ss, to see whether the page server listens: two v1.1 runs checked the port with
# Windows' netstat.
RUN apt-get update \
    && apt-get install -y --no-install-recommends net-tools iproute2 \
    && rm -rf /var/lib/apt/lists/*

# Chrome first on the dock and the agent's handler for web pages and HTML files.
RUN printf '%s\n' '[org/gnome/shell]' \
        "favorite-apps=['google-chrome.desktop', 'org.gnome.Terminal.desktop', 'org.gnome.Nautilus.desktop', 'org.gnome.gedit.desktop', 'org.gnome.Calculator.desktop']" \
        > /etc/dconf/db/local.d/03-shell-dock \
    && dconf update \
    && printf '%s\n' '[Default Applications]' 'text/html=google-chrome.desktop' \
        'application/xhtml+xml=google-chrome.desktop' 'x-scheme-handler/http=google-chrome.desktop' \
        'x-scheme-handler/https=google-chrome.desktop' > /home/user/.config/mimeapps.list \
    && chown user:user /home/user/.config/mimeapps.list

# The container reports the Host's 128 CPUs; thread pools are held to the 4 CPUs of v1.1's
# c4-standard-4.
ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4

# The v1.1 task directory. assets/variant_1/ is v1.1's data release for
# input/ (v1.1's start_http_server.bat is left out, as is its encrypted reference archive);
# assets/added/ the IRS files beside the source pages: the blank 2025 Form W-2 (IRS prior-year
# copy) in place of v1.1's 2026 edition, the blank Form 1099-INT (Rev. January 2024), the file this
# Task family's other variants ship, and forms/i1040gi-2025-tax-table.pdf, pages 68-80 of the
# IRS's 2025 Instructions for Form 1040 (i1040gi.pdf of February 2026) unchanged: the 2025 Tax
# Table and the Tax Computation Worksheet; overrides/ the edited and added text files (the taxpayer's
# narrative, the README, the W-2 page labelled 2025, the stylesheet without its Google Fonts
# import, the family's 1099-INT page and its data, and software/start_http_server.sh). Directories
# below the variant root are 0755, files 0644 and the launcher 0755, and every entry carries one modification time
# (2026-10-27 00:00 UTC), so no rewritten or added input stands out by its timestamp.
ARG BASE=/media/user/data/agenthle/business_finance/taxform_4_1/variant_1
COPY assets/variant_1/ ${BASE}/
COPY assets/added/ ${BASE}/
COPY overrides/ ${BASE}/
RUN install -d -o user -g user ${BASE}/output \
    && find ${BASE} -type d -exec chmod 0755 {} + \
    && find ${BASE} -type f -exec chmod 0644 {} + \
    && chmod 0755 ${BASE}/software/start_http_server.sh \
    && chown root:root /media/user/data/agenthle /media/user/data/agenthle/business_finance \
        /media/user/data/agenthle/business_finance/taxform_4_1 \
    && chown root:user ${BASE} && chmod 1775 ${BASE} \
    && find ${BASE} -exec touch -h -d @1793059200 {} +

# Smoke test, as the agent with a scratch home: the staged files are exactly the expected set with
# one timestamp; Chrome, Node.js (with its built-in WebSocket, which v1.1 runs drove Chrome's
# DevTools protocol with) and Python run; the launcher serves every page and the Tax Table on
# localhost:8080; and Chrome renders the three pages with the source forms' values loaded by their
# own scripts.
# Chrome and Node.js keep temporary files in TMPDIR, which is a scratch directory removed after.
COPY --chmod=0755 smoke_test.sh /tmp/smoke_test.sh
USER user
RUN mkdir /tmp/smoke-tmp && HOME=/tmp/smoke-home TMPDIR=/tmp/smoke-tmp /tmp/smoke_test.sh ${BASE}
USER root
RUN rm -rf /tmp/smoke_test.sh /tmp/smoke-home /tmp/smoke-tmp \
    && test -z "$(find /home/user ! -user user)" \
    && test "$(ls -A /tmp | LC_ALL=C sort | tr '\n' ' ')" = "runtime-user "
