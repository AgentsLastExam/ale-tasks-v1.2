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

# The task's runtime in the system Python: every package of v1.1's input/runtime_env/uv.lock at
# its locked version (all have CPython 3.12 wheels). v1.1's software/python_with_task_deps.sh ran
# `uv run --frozen` over that lock, which downloads the packages; it now runs this Python.
RUN python -m pip install --no-cache-dir \
        numpy==2.1.3 pandas==2.2.3 scipy==1.15.3 statsmodels==0.14.4 patsy==1.0.2 \
        packaging==26.1 python-dateutil==2.9.0.post0 pytz==2026.1.post1 six==1.17.0 tzdata==2026.1 \
    && python -m pip check

# Numerical libraries use the 4 CPUs the Task declares, not the Host's cores that
# os.cpu_count() reports.
ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4

# The v1.1 task directory: input/ from the v1.1 data release (assets/, without runtime_env/, which
# only fed uv) plus CDC's NHANES 1999-2000 codebooks for the seven components the tables come from
# (assets/base/input/codebooks/, the pages as CDC serves them, checked below), the corrected
# task_spec.txt, the codebooks' README.txt and the rewritten software/python_with_task_deps.sh
# (overrides/), and an empty output/. Owned by the agent; directories and the wrapper 0755,
# files 0644; every path has the same mtime (2026-10-27 00:00 UTC), so modification times do not
# tell which inputs this rebuild edited. Codebook sources: https://wwwn.cdc.gov/Nchs/Data/Nhanes/Public/1999/DataFiles/<NAME>.htm,
# downloaded 2026-11-22.
ARG BASE=/media/user/data/agenthle/health_medicine/nhanes_confounder_sensitivity_analysis/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN cd ${BASE}/input && printf '%s\n' \
        "9a2966525b187d159b61a8942ae59868726d706a42ea17aa64e3744a10fb39f3  3.demographics_clean_cycle1.csv" \
        "307c09201d7ef8d07e8c1fc3ccbe954614f7d4745eedcdcbb07885c8dede5525  5.medications_clean_cycle1.csv" \
        "b552cde2e29068fbe157489b9da983a74447d1931d13b559bbcefc744ec30376  7.questionnaire_clean_cycle1.csv" \
        "4222c212d064b00ef9139f8b02eb94a25f4a070d98e6e79b5f266f2f16535c24  8.response_clean_cycle1.csv" \
        "8632beb3eadae229df58614f6432f6b13ac7b1c82fa43070f1aa26b0ad73b506  output_contract.json" \
        "3757ef13473397ba968273ee4e7d449c3e2dfa0adb45a0faabddd438ff3e23f9  codebooks/DEMO.htm" \
        "f9c9db1560e655f9a69a82b32302e4187284f4a075e321b8f74d2a24b15f3f88  codebooks/MCQ.htm" \
        "a03f92030577466d83651d95b34664bd271c5c82e951a3a8a6fd45be505bac88  codebooks/BPQ.htm" \
        "69ebebac38aa7ac3d11d49686d488ebfba153e1a1496805c9fc487a79d1bd669  codebooks/DIQ.htm" \
        "79604a8a8861e2983e289742bb1684eb4fe3e86940710353dfceb7b2adb5216a  codebooks/BMX.htm" \
        "7b197fe9b06c5839562aae17d2ea7f79385eea138fc97bea3245fbbfffd22b15  codebooks/LAB11.htm" \
        "0158e2dac68c1d6c6e55b8984d40609284e390acac1b94d8baf2b728776dad37  codebooks/RXQ_RX.htm" \
        | sha256sum -c - \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/health_medicine \
        /media/user/data/agenthle/health_medicine/nhanes_confounder_sensitivity_analysis ${BASE} \
    && chmod 0755 /media/user /media/user/data /media/user/data/agenthle \
        /media/user/data/agenthle/health_medicine \
        /media/user/data/agenthle/health_medicine/nhanes_confounder_sensitivity_analysis \
    && find ${BASE} -type d -exec chmod 0755 {} + \
    && find ${BASE} -type f -exec chmod 0644 {} + \
    && chmod 0755 ${BASE}/software/python_with_task_deps.sh \
    && find ${BASE} -exec touch -h -d @1793059200 {} + \
    && test "$(find ${BASE} -printf '%T@\n' | sort -u)" = 1793059200.0000000000

# Build check, as the agent with a scratch HOME: python, python3 and the wrapper (called as
# `wrapper script`, `wrapper python ...`, `wrapper python3 ...`, `wrapper -c`, `wrapper -m`) run
# this Python with the locked versions, and a logistic fit through the statsmodels formula API
# runs on the staged inputs.
COPY smoke_test.sh /tmp/smoke_test.sh
RUN smoke=$(mktemp -d) && chown user:user "$smoke" \
    && runuser -u user -- env HOME="$smoke" bash /tmp/smoke_test.sh ${BASE} \
    && rm -rf "$smoke" /tmp/smoke_test.sh \
    && test -z "$(find ${BASE} -name __pycache__)" \
    && test -z "$(find ${BASE}/output -mindepth 1)" \
    && test "$(find ${BASE} -printf '%T@\n' | sort -u)" = 1793059200.0000000000 \
    && test -z "$(find /home/user ! -user user)"
