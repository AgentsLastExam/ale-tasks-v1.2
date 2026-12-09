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

# The Task's own PDF runtime, input/runtime_env/pyproject.toml, in the system Python: PyMuPDF
# 1.26.6 and pypdf 6.4.2. v1.1's VM had neither (14 runs found fitz missing, 10 installed both
# over the network). The pymupdf command goes on the agent's PATH; Poppler is in the common tools.
RUN python -m pip install --no-cache-dir pymupdf==1.26.6 pypdf==6.4.2 \
    && ln -s /opt/python/bin/pymupdf /usr/local/bin/pymupdf

ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4

# The v1.1 task directory: input/ from the v1.1 data release; the BAC's Med-Arb Expedited Rules
# (调仲对接快速程序规则, in force from 2025-04-15, whose article 3 sets the fast procedure's scope)
# as an eighth document, the BAC's own PDF byte for byte (environment/assets/bac_rules, from
# https://www.bjac.org.cn/upload/file/download/2025-05-19/27e9da12-7ad8-4750-81b9-ccc35221eec5.pdf,
# sha256 in document_manifest.json); and this rebuild's input and software files (overrides/):
# cases.json, task_brief.md and output_contract.json with v1.1's five cases and six more, the brief
# with the instruction's paths and eight documents, document_manifest.json listing doc_08,
# software/python3.12 running /opt/python's Python (v1.1's ran a /usr/bin/python3.12 the machine
# lacked, mode 0644), software/README.txt without v1.1's stage line. Directories 0755, files 0644,
# the entry point 0755; output/ is empty. Everything under the task directory carries one
# modification time (v1.1's snapshot date), so no rewritten or added input stands out by its
# mtime. v1.1's encrypted reference archive is not staged.
ARG BASE=/media/user/data/agenthle/legal/legal_dr_fees_01/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user assets/bac_rules/ ${BASE}/input/documents/
COPY --chown=user:user overrides/ ${BASE}/
RUN chmod -R u=rwX,go=rX ${BASE} \
    && chmod 0755 ${BASE}/software/python3.12 \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/legal \
        /media/user/data/agenthle/legal/legal_dr_fees_01 ${BASE} \
    && find ${BASE} -exec touch -h -d @1793059200 {} +

COPY --chmod=0755 smoke.sh /tmp/smoke.sh
RUN su user -s /bin/bash -c "/tmp/smoke.sh ${BASE}" && rm /tmp/smoke.sh \
    && test -z "$(find /home/user ! -user user)"
