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

# Numerical libraries use the 4 CPUs the Task declares, not the Host's cores.
ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4

# The verifier runs on this image and reruns the submitted CLI as this account (tests/isolation.py):
# no home, no login shell, no group but its own.
RUN useradd --system --user-group --no-create-home --home-dir /nonexistent \
        --shell /usr/sbin/nologin marccli

# The v1.1 task directory: input/ from the v1.1 data release (assets/), software/ (a python3.12
# wrapper that runs this image's Python, and its note without "Linux VM") and the starter's
# OUTPUT_CONTRACT.md with the authority_replacements count defined (overrides/), and an empty
# output/. Owned by the agent; directories and the wrapper 0755, files 0644. No reference archive.
ARG BASE=/media/user/data/agenthle/education_info/marc_remediation_folio_overlay/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN cd ${BASE} \
    && printf '%s\n' \
        "c5f32584948e245b13b09cae4648a8f9f22162b372f4134c9af533e9f64235fd  input/starter_project/BUNDLE_MANIFEST.md" \
        "0588507ac3f3d46f8713f4403912a81fc5aaa2a56c650e1119b05c46280f323c  input/starter_project/catalog_remediation_lib.py" \
        "e95c5f3a70944483e4253345fd71676d7fa994034d4d7777eda6692c6030f998  input/starter_project/input/public_case/authority_map.csv" \
        "aaef119afa54c4681b11a3cdf4bc1ba05840e354513684980b81923b05f464e1  input/starter_project/input/public_case/cataloging_policy.md" \
        "c1f2baedc425ed97b2a829d43dcce210308432519641581bab8e5ba5e5a15f84  input/starter_project/input/public_case/folio_instances.csv" \
        "b1a6dd56ec39a9ddae5b312948362a013bcad9ce094a63499f45d68d9e699f39  input/starter_project/input/public_case/legacy_records.mrk" \
        "aeb787ccc11527269f573d6fb746ea91a27015f8ed3b6d84bc937830fb60a259  input/starter_project/input/public_case/legacy_records.xml" \
        "4b1a7ff17d90cb83feb21fbf652d970337ad043c88730ef3a2c09c0e6d843fbb  input/starter_project/input/public_case/location_map.csv" \
        "de0f3d02e2e005b0d9e4cbb42c2e071085cf5906f67e2ab5dcd385ca1562f209  input/starter_project/README.md" \
        "a82252ae42e3c11c72d6209e0596776c53f73ba0cdc6063325e0d28d3b72a382  input/starter_project/scripts/remediate_catalog.py" \
        "2251d0d6738bb0909920b0a9c7e3e8f82fca4ca3ec4315e168112ed5df650038  input/starter_project/TASK_PROMPT.md" \
        "2251d0d6738bb0909920b0a9c7e3e8f82fca4ca3ec4315e168112ed5df650038  input/TASK_PROMPT.md" \
        "f791798d9d6d5833cf4dc0fb3c63798f22a069e742a69555da3d7ed1ad4a9772  input/task_spec.md" \
        | sha256sum -c --quiet - \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/education_info \
        /media/user/data/agenthle/education_info/marc_remediation_folio_overlay ${BASE} \
    && chmod 0755 /media/user /media/user/data /media/user/data/agenthle \
        /media/user/data/agenthle/education_info \
        /media/user/data/agenthle/education_info/marc_remediation_folio_overlay \
    && find ${BASE} -type d -exec chmod 0755 {} + \
    && find ${BASE} -type f -exec chmod 0644 {} + \
    && chmod 0755 ${BASE}/software/python3.12

# Build check, as the agent with a scratch HOME: the python3.12 wrapper and python3 are this
# image's Python 3.12 with the standard packages; the starter's helper parses the public batch;
# the untouched starter CLI stops with its NotImplementedError; the verifier's account exists.
COPY smoke_test.sh /tmp/smoke_test.sh
RUN smoke=$(mktemp -d) && chown user:user "$smoke" \
    && runuser -u user -- env HOME="$smoke" bash /tmp/smoke_test.sh ${BASE} "$smoke" \
    && rm -rf "$smoke" /tmp/smoke_test.sh \
    && find ${BASE} -name __pycache__ -prune -exec rm -rf {} + \
    && id marccli \
    && test -z "$(find /home/user ! -user user)"
