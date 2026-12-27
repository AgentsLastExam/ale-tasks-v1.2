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

# The Task's own runtime in the system Python: input/runtime_env/uv.lock's branch for Python >= 3.11
# (this Python is 3.12), every package of it at the locked version. v1.1 told the agent to build
# it with uv sync or pip install, which need the network; no uv is installed.
RUN python -m pip install --no-cache-dir \
        numpy==2.4.6 pandas==3.0.3 scipy==1.17.1 statsmodels==0.14.6 matplotlib==3.11.0 \
        scikit-learn==1.9.0 seaborn==0.13.2 \
        contourpy==1.3.3 cycler==0.12.1 fonttools==4.63.0 joblib==1.5.3 kiwisolver==1.5.0 \
        narwhals==2.22.1 packaging==26.2 patsy==1.0.2 pillow==12.2.0 pyparsing==3.3.2 \
        python-dateutil==2.9.0.post0 six==1.17.0 threadpoolctl==3.6.0 \
    && python -m pip check

# Numerical libraries use the 4 CPUs the Task declares, not the host's cores that os.cpu_count()
# reports in a container (LOKY_MAX_CPU_COUNT is joblib's, under scikit-learn).
ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 LOKY_MAX_CPU_COUNT=4

# The v1.1 task directory: input/ from the v1.1 data release (assets/, without the release's
# broken input/runtime_env/.venv), this rebuild's corrected text files (overrides/: the input
# briefs and software/README.txt) and an empty output/. Owned by the agent, directories 0755 and
# files 0644. The release's reference.7z is not staged.
ARG BASE=/media/user/data/agenthle/life_sciences/tcga_brca_deg_analysis/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN chmod -R u=rwX,go=rX ${BASE} \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/life_sciences \
        /media/user/data/agenthle/life_sciences/tcga_brca_deg_analysis ${BASE}

# No answer is in the image: no reference archive or directory, no v1.1 submitter evaluator and no
# solution script (v1.1's August images had a task-root run_analysis.py), and no runtime_env/.venv.
RUN found=$( { find / -xdev \( -name submitter_evaluate.py -o -name run_analysis.py \) -print; \
               find /media /home /root -xdev \( -iname 'reference*' -o -name .venv -o -name '*.7z' \) -print; } 2>/dev/null || true ) \
    && if [ -n "$found" ]; then echo "answer material in the image: $found" >&2; exit 1; fi

# Build check, as the agent with a scratch HOME: the locked packages import at their versions and a
# small Welch + BH + PCA + plot run on the staged inputs works headless.
COPY smoke_test.py /tmp/smoke_test.py
RUN smoke=$(mktemp -d) && chown user:user "$smoke" \
    && runuser -u user -- env HOME="$smoke" MPLCONFIGDIR="$smoke/mpl" python3 /tmp/smoke_test.py ${BASE}/input "$smoke" \
    && rm -rf "$smoke" /tmp/smoke_test.py
