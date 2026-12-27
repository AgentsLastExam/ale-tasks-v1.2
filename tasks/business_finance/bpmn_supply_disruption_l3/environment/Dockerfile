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

# requests and lxml: v1.1 runs found both preinstalled and used them to drive Flowable's REST
# API and to edit the BPMN XML; the verifier runs on this image and uses both. curl comes with
# the base. libxml2-utils (xmllint): two v1.1 configurations reached for it and found none.
RUN python -m pip install --no-cache-dir requests==2.32.5 lxml==6.0.2 \
    && apt-get update \
    && apt-get install -y --no-install-recommends libxml2-utils \
    && rm -rf /var/lib/apt/lists/*

# Numerical libraries use the 4 CPUs the Task declares, not the Host's cores that
# os.cpu_count() reports.
ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4

# Flowable 6.5.0 as a native service instead of v1.1's Docker Compose stack
# (flowable/all-in-one:6.5.0), which needs nested Docker. It is the REST application of the
# 6.5.0 release on the Java 11 runtime its official image ships, with an in-memory H2 database,
# served where v1.1's stack served the API: http://localhost:8080/flowable-task/process-api/
# (admin / test). supervisord starts it with the machine under its own account
# (flowable/flowable.conf); environment/setup/setup.sh deploys the original process.
#   flowable-rest.war: /app.war of docker.io/flowable/flowable-rest:6.5.0
#     (sha256:96ed076e04286f2b21cdeee0b68a77606176ee1692dea3f51562e95d3c15ccf5)
#   OpenJDK11U-jre_x64_linux_hotspot_11.0.6_10.tar.gz: AdoptOpenJDK 11.0.6+10, the JRE of that
#     image (github.com/AdoptOpenJDK/openjdk11-binaries, release jdk-11.0.6+10)
COPY assets/softwares/flowable_rest_6_5_0/ /tmp/flowable/
RUN cd /tmp/flowable \
    && echo "82d453b72def477b2f9bef9b10e07991bb665dd39cd7cb9f1915946e0d0fec72  flowable-rest.war" | sha256sum -c - \
    && echo "c5a4e69e2be0e3e5f5bb7c759960b20650967d0f571baad4a7f15b2c03bda352  OpenJDK11U-jre_x64_linux_hotspot_11.0.6_10.tar.gz" | sha256sum -c - \
    && mkdir -p /opt/flowable/jre \
    && tar -xzf OpenJDK11U-jre_x64_linux_hotspot_11.0.6_10.tar.gz -C /opt/flowable/jre --strip-components=1 \
    && install -m 0644 flowable-rest.war /opt/flowable/flowable-rest.war \
    && cd / && rm -rf /tmp/flowable \
    && chown -R root:root /opt/flowable \
    && useradd --system --home-dir /var/lib/flowable --create-home --shell /usr/sbin/nologin flowable \
    && install -d -o flowable -g flowable -m 0755 /var/log/flowable
COPY --chmod=0644 flowable/application.properties /opt/flowable/application.properties
COPY --chmod=0644 flowable/flowable.conf /etc/supervisor/conf.d/40-flowable.conf

# The v1.1 task directory: input/ from the v1.1 data release, then the inputs this rebuild
# changes (overrides/, see task.toml), and an empty output/, owned by the agent (directories
# 0755, files 0644). v1.1's docker-compose.yml and software/README.txt, which only described the
# Docker stack, and its encrypted reference archive are left out.
ARG BASE=/media/user/data/agenthle/business_finance/bpmn_supply_disruption_l3/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN rm ${BASE}/input/starter_project/docker-compose.yml \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/business_finance \
        /media/user/data/agenthle/business_finance/bpmn_supply_disruption_l3 ${BASE} \
    && chmod 0755 /media/user /media/user/data /media/user/data/agenthle \
        /media/user/data/agenthle/business_finance \
        /media/user/data/agenthle/business_finance/bpmn_supply_disruption_l3 \
    && find ${BASE} -type d -exec chmod 0755 {} + \
    && find ${BASE} -type f -exec chmod 0644 {} +

# Smoke test at build time, with a scratch HOME so nothing lands in /home/user: the JRE runs and
# the scenario suite and the starter BPMN parse with the agent's Python.
RUN HOME=$(mktemp -d) /opt/flowable/jre/bin/java -version \
    && HOME=$(mktemp -d) python -c "import json, lxml.etree as E, requests; \
json.load(open('${BASE}/input/starter_project/test_scenarios_L3.json')); \
E.parse('${BASE}/input/starter_project/original_process.bpmn20.xml')" \
    && xmllint --noout ${BASE}/input/starter_project/original_process.bpmn20.xml \
    && rm -rf /tmp/tmp.*
