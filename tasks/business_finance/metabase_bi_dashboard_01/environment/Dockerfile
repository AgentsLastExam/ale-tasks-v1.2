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

# jsonschema, for checking dashboard_metrics.json against input/output_schema.json: 15 v1.1 runs
# installed it from the network for that. requests, which v1.1 runs used to call Metabase's REST
# API (three found it missing, one installed it; v1.1's machine had 2.25.1).
RUN python -m pip install --no-cache-dir \
        jsonschema==4.26.0 attrs==26.1.0 jsonschema-specifications==2025.9.1 referencing==0.37.0 \
        rpds-py==2026.9.1 typing-extensions==4.16.0 \
        requests==2.32.5 urllib3==2.8.0 certifi==2026.11.20 charset-normalizer==3.5.2 idna==3.20 \
    && ln -s /opt/python/bin/jsonschema /usr/local/bin/jsonschema \
    && ln -s /opt/python/bin/normalizer /usr/local/bin/normalizer

# Temurin JRE 21.0.10+7, the Java runtime v1.1's machine ran Metabase on (it had no JDK).
ARG JRE_SHA256=991be6ac6725e76109ecbd131d658f992dcbeacba3a8b4b6650302c8012b52fb
RUN curl -fsSLo /tmp/jre.tar.gz \
        "https://github.com/adoptium/temurin21-binaries/releases/download/jdk-21.0.10%2B7/OpenJDK21U-jre_x64_linux_hotspot_21.0.10_7.tar.gz" \
    && echo "${JRE_SHA256}  /tmp/jre.tar.gz" | sha256sum -c - \
    && mkdir -p /opt/java/jre-21 && tar -xzf /tmp/jre.tar.gz -C /opt/java/jre-21 --strip-components=1 \
    && rm /tmp/jre.tar.gz && chown -R root:root /opt/java \
    && ln -s /opt/java/jre-21/bin/java /usr/local/bin/java \
    && java -version
ENV JAVA_HOME=/opt/java/jre-21

# Firefox ESR 153.7.0, the browser for Metabase's web interface (v1.1's machine had Edge and
# Chrome; Ubuntu 22.04 ships browsers only as snaps, which do not run in a container). Mozilla's
# release tarball, checked against its SHA256SUMS; a policy turns off updates, the first-run
# pages, the default-browser check and the offer to save the Metabase login, and it is the
# agent's handler for links.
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
        '  "OfferToSaveLogins": false,' \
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
RUN install -d -o user -g user /home/user/.config \
    && printf '%s\n' '[Default Applications]' 'text/html=firefox.desktop' \
        'application/xhtml+xml=firefox.desktop' 'x-scheme-handler/http=firefox.desktop' \
        'x-scheme-handler/https=firefox.desktop' > /home/user/.config/mimeapps.list \
    && chown user:user /home/user/.config/mimeapps.list

ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4

# The v1.1 task directory: input/ and software/ from the v1.1 data release (metabase.jar
# 0.54.3, the Business Analytics SQLite file and the seeded H2 application database), then this
# rebuild's corrections (overrides/: requirements.md), owned by the agent. software/ gains
# start_metabase.sh in place of v1.1's launch_metabase.bat; v1.1's software/plugins/ (drivers
# Metabase extracts from its jar on start) and its one-line README are left out.
# repair_app_db.py fixes the seed's stale identity counters and its Windows SQLite path (see
# there); /opt/metabase/seed keeps a root-owned copy of the repaired seed, which the verifier
# starts its own Metabase on.
ARG BASE=/media/user/data/agenthle/business_finance/metabase_bi_dashboard_01/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user assets/base/software/ ${BASE}/software/
COPY --chown=user:user overrides/ ${BASE}/
COPY --chown=user:user --chmod=0755 start_metabase.sh ${BASE}/software/start_metabase.sh
COPY repair_app_db.py /tmp/repair_app_db.py
RUN cd ${BASE}/software \
    && sed -i 's/[Rr]ounded to 2 decimal places/& (optional; full precision accepted)/g' "${BASE}/input/output_schema.json" \
    && printf '%s\n' \
        '10f87e342b8d4acaa1f6d97ccd494831989114f5ce035ffabc2f5ff9794a72fd  metabase.jar' \
        '559508ef241ac310ffc2d59a337a0723b885aa2567971a89e585709f0b8f2de8  sample_business.sqlite' \
        '395c47afc8563420a6fdc76a5a44680950422e8ff89fae6bdc4489da309887e7  app_db/metabase-app.mv.db' \
        | sha256sum -c - \
    && HOME=/tmp python -I /tmp/repair_app_db.py ${BASE}/software/metabase.jar \
        ${BASE}/software/app_db/metabase-app.mv.db ${BASE}/software/sample_business.sqlite \
    && rm -f /tmp/repair_app_db.py ${BASE}/software/app_db/*.trace.db \
    && install -d -m 0755 /opt/metabase/seed \
    && install -m 0444 ${BASE}/software/app_db/metabase-app.mv.db /opt/metabase/seed/metabase-app.mv.db \
    && install -d -o user -g user ${BASE}/output ${BASE}/software/plugins \
    && chown -R user:user ${BASE} \
    && chmod -R u+rwX,go+rX,go-w ${BASE} \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/business_finance \
        /media/user/data/agenthle/business_finance/metabase_bi_dashboard_01

# The accounts the verifier runs its own Metabase (mbcheck) and H2 Recover (mbrecover) as, apart
# from each other since Recover parses the agent's file (tests/dashboard.py).
RUN useradd --system --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin mbcheck \
    && useradd --system --no-create-home --home-dir /nonexistent --shell /usr/sbin/nologin mbrecover

# Smoke test, as the agent with a scratch HOME: Java 21, start_metabase.sh starting Metabase on
# a copy of the application database, every API call a dashboard needs succeeding the first
# time, Firefox loading the login page, jsonschema, and Recover reading the result back; the
# build fails otherwise. The desktop is checked by the env-gui-check calibration case.
COPY --chmod=0755 smoke.sh /tmp/smoke.sh
RUN su user -s /bin/bash -c "/tmp/smoke.sh ${BASE}" && rm -rf /tmp/smoke.sh /tmp/hsperfdata_* \
    && test -z "$(find /home/user ! -user user)"
