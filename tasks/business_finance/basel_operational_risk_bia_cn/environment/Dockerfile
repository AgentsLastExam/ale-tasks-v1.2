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

# LibreOffice Calc, the task card's spreadsheet application, with CJK fonts for the Chinese
# event descriptions.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libreoffice-calc fonts-noto-cjk \
    && rm -rf /var/lib/apt/lists/*

# The v1.1 task directory: input/ from the v1.1 data release, owned by the agent, with this
# rebuild's corrections (overrides/): business_line_policy.md states how the mapping workbook is
# applied, without which v1.1's business-line labels could not be derived; the events are
# shuffled and renumbered, since v1.1's order and dates gave away the loss-event categories; the
# parameters workbook gives three years of income statements and Basel II paragraph 650's
# gross-income definition in place of each year's gross income, and no longer attributes the
# task's capital convention to Basel. v1.1's
# software/ held only a note on usable tools, a wrapper around /usr/bin/libreoffice and an
# interpreter binary without its library, and is left out.
ARG BASE=/media/user/data/agenthle/business_finance/basel_operational_risk_bia_cn/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/business_finance \
        /media/user/data/agenthle/business_finance/basel_operational_risk_bia_cn ${BASE}
