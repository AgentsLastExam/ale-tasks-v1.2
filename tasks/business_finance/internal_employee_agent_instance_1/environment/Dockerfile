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

# The v1.1 task directory: the rules, the two knowledge bases, the sessions, the stubs and the
# web-search grounding from the v1.1 data release (assets/), with this rebuild's stubs.py and
# queries.json and transcript rules (overrides/): the stubs' sick-pay figure agrees with the grounding, the email
# message ID is a call counter, the real-API hints are gone, and 10.2 gives a personal mobile
# number. v1.1's empty software/README.txt and its reference archive are left out. The agent
# owns the directory, directories 0755 and files 0644. The verifier's bash, jq and GNU grep
# come from the common tools above (the separate verifier runs on this image).
ARG BASE=/media/user/data/agenthle/business_finance/internal_employee_agent_instance_1/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN chmod -R u=rwX,go=rX ${BASE} \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/business_finance \
        /media/user/data/agenthle/business_finance/internal_employee_agent_instance_1 ${BASE} \
    && su user -s /bin/bash -c "cd /tmp && PYTHONDONTWRITEBYTECODE=1 python3 -c \
        'import sys; sys.path.insert(0, \"${BASE}/input\"); import stubs; \
         assert stubs.send_hr_email(\"s\", \"b\")[\"message_id\"] == \"stub-00000001\"; \
         assert \"118.75\" in stubs.search_web(\"statutory sick pay\"); \
         assert stubs.create_jira_ticket(\"s\", \"d\")[\"ticket_id\"] == \"IT-1000\"'" \
    && test ! -e ${BASE}/input/__pycache__
