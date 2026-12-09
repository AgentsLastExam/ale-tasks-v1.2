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

# Numerical libraries use the 4 CPUs the Task declares, not the host's cores.
ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4

# The v1.1 task directory: input/ from the v1.1 data release (assets/): the ten SSE source files
# (DOCX and one XLSX), their UTF-8 text mirrors and document_manifest.json, unchanged, and this
# rebuild's task_brief.md, question_set.json and output_contract.json (overrides/: question 3 names
# the software's French name, questions 1 and 2 add structured questions); and an empty output/.
# v1.1's software/README.txt (scaffolding: "No special software is required") and reference.7z are
# left out. Owned by the agent, directories 0755 and files 0644. Every input then gets one
# timestamp, v1.1's data snapshot (2026-10-27 00:00 UTC): COPY keeps each source file's, which
# would mark the rewritten ones.
ARG BASE=/media/user/data/agenthle/business_finance/sse_northbound_programmatic_trading_01/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/base/ ${BASE}/
RUN chmod -R u=rwX,go=rX ${BASE} \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/business_finance \
        /media/user/data/agenthle/business_finance/sse_northbound_programmatic_trading_01 ${BASE} \
    && find ${BASE}/input -exec touch -h -d @1793059200 {} +

# Build check, as the agent with a scratch HOME: openpyxl opens the staged workbook, every DOCX is
# a readable zip, the manifest's hashes match the staged files, the output contract is valid JSON
# and every file and directory under input/ carries the one timestamp.
RUN smoke=$(mktemp -d) && chown user:user "$smoke" \
    && runuser -u user -- env HOME="$smoke" python3 -c "import hashlib, json, pathlib, sys, zipfile, openpyxl; \
i = pathlib.Path(sys.argv[1]); m = json.loads((i / 'document_manifest.json').read_text()); \
[zipfile.ZipFile(i / e['staged_source_path']).testzip() for e in m]; \
assert all(hashlib.sha256((i / e['staged_source_path']).read_bytes()).hexdigest() == e['sha256'] for e in m); \
openpyxl.load_workbook(i / m[0]['staged_source_path']); json.loads((i / 'output_contract.json').read_text()); \
times = {p.lstat().st_mtime_ns for p in [i, *i.rglob('*')]}; assert times == {1793059200 * 10**9}, times; \
print('staged inputs ok:', len(m), 'documents, one timestamp')" ${BASE}/input \
    && rm -rf "$smoke"
