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

# column (bsdextrautils), which v1.1's VM had and two of its configurations used to lay out tables.
RUN apt-get update \
    && apt-get install -y --no-install-recommends bsdextrautils=2.37.2-4ubuntu3.6 bubblewrap \
    && rm -rf /var/lib/apt/lists/*

# The task's runtime in the system Python: the 14 packages of v1.1's input/runtime_env/uv.lock
# at its versions (the lock asks for Python 3.10; these wheels install and work on 3.12), and
# jsonschema for checking outputs against the staged 2020-12 schemas (v1.1's VM had 3.2.0,
# which predates that draft). v1.1's wrapper built this with `uv run --locked` over the network
# inside output/. Console scripts are linked onto the agent's PATH.
RUN python -m pip install --no-cache-dir \
        pdfplumber==0.11.7 pypdf==5.4.0 pydantic==2.11.3 \
        pdfminer-six==20250506 pypdfium2==5.7.0 pillow==12.2.0 cryptography==46.0.7 cffi==2.0.0 \
        pycparser==3.0 charset-normalizer==3.4.7 pydantic-core==2.33.1 annotated-types==0.7.0 \
        typing-extensions==4.15.0 typing-inspection==0.4.2 \
        jsonschema==4.25.1 jsonschema-specifications==2025.9.1 referencing==0.36.2 \
        rpds-py==0.27.1 attrs==25.3.0 \
    && for tool in pdfplumber pdf2txt.py dumppdf.py pypdfium2 jsonschema normalizer; do \
         ln -s /opt/python/bin/$tool /usr/local/bin/$tool; done

# The v1.1 task directory. input/ is v1.1's data release plus the eight Exhibit 13s
# (<stem>_EX13.pdf beside their 10-Ks) and this rebuild's text changes (overrides/); it is
# read-only for the agent, and PYTHONDONTWRITEBYTECODE (task.toml) keeps importing its
# determinism_config.py from writing __pycache__ there. software/python_with_task_deps.sh keeps
# the path the instruction names and runs the system Python. output/ belongs to the agent.
# Every file and directory then gets one timestamp, v1.1's data snapshot (2026-10-27 00:00 UTC):
# COPY keeps each source file's, which would mark the rewritten and added inputs.
ARG BASE=/media/user/data/agenthle/business_finance/sec_10k_financial_parsing/base
COPY --chown=root:root assets/base/input/ ${BASE}/input/
COPY --chown=root:root overrides/ ${BASE}/
RUN chmod -R u=rwX,go=rX ${BASE}/input \
    && chmod 0755 ${BASE}/software ${BASE}/software/python_with_task_deps.sh \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/business_finance \
        /media/user/data/agenthle/business_finance/sec_10k_financial_parsing ${BASE} \
    && find ${BASE} -exec touch -h -d @1793059200 {} +

COPY smoke_test.py /tmp/smoke_test.py
RUN su user -s /bin/bash -c "HOME=/tmp/smoke-home python /tmp/smoke_test.py ${BASE}" \
    && rm -rf /tmp/smoke_test.py /tmp/smoke-home
