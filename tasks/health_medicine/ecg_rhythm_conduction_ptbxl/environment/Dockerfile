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

# The Task's modelling stack in the agent's Python, offline: CPU-only PyTorch 2.11.0 (v1.1's
# Windows VM had torch 2.6.0+cu124, imported in 16 of its 34 configurations), wfdb for the WFDB
# records (missing in 8 configurations), scikit-learn, LightGBM, XGBoost (its CPU-only wheel) and
# NeuroKit2, which v1.1 runs installed over the network, with every dependency pinned; tqdm and
# seaborn, which v1.1 runs imported without installing (v1.1's Linux VM image has both), and
# psutil, which two v1.1 runs looked for to watch memory. No Keras, TensorFlow or h5py (nothing
# on the normal route needs them) and no ECG model of any kind.
RUN python -m pip install --no-cache-dir \
        --index-url https://download.pytorch.org/whl/cpu --extra-index-url https://pypi.org/simple \
        torch==2.11.0+cpu jinja2==3.1.6 markupsafe==3.0.4 filelock==4.3.0 fsspec==2026.9.0 \
        mpmath==1.3.0 networkx==3.7 setuptools==81.0.0 sympy==1.14.0 typing-extensions==4.16.0 \
    && python -m pip install --no-cache-dir \
        wfdb==5.0.0 soundfile==0.14.0 cffi==2.1.1 pycparser==3.12 requests==2.34.2 \
        certifi==2026.11.20 charset-normalizer==3.5.2 idna==3.20 urllib3==2.8.0 aiohttp==3.14.5 \
        aiohappyeyeballs==2.7.1 aiosignal==1.4.0 attrs==26.1.0 frozenlist==1.8.0 multidict==7.2.1 \
        propcache==0.5.4 yarl==1.25.1 \
        scikit-learn==1.9.1 joblib==1.6.0 threadpoolctl==3.8.0 narwhals==2.29.0 cloudpickle==3.1.3 \
        lightgbm==4.7.0 xgboost-cpu==3.4.1 neurokit2==0.3.0 pywavelets==1.10.0 \
        tqdm==4.70.1 seaborn==0.13.2 psutil==7.2.2 \
    && python -m pip check

# The packages' command-line tools (torchrun, f2py, ...) live in /opt/python/bin, which is not on
# the agent's PATH; link each one that /usr/local/bin does not already have.
RUN for f in /opt/python/bin/*; do n=$(basename "$f"); [ -e "/usr/local/bin/$n" ] || ln -s "$f" "/usr/local/bin/$n"; done

# Numerical libraries, PyTorch and joblib's process pools use the 4 CPUs the Task declares, not
# the Host's cores that os.cpu_count() reports.
ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4 LOKY_MAX_CPU_COUNT=4

# The v1.1 task directory with the new test half: 1,117 of v1.1's 2,263 anonymised records (their
# 989 patients, picked by a fixed seed), with record_ids.csv, template_output.csv and a neutral
# label_codebook.csv that states the label rule (overrides/), plus input/training/: PTB-XL 1.0.3
# (CC BY 4.0) without any record of those patients, that is 20,486 records at 100 Hz and 500 Hz in
# PTB-XL's own layout (v1.1's other 1,146 test records among them), scp_statements.csv, LICENSE.txt
# and ptbxl_database.csv with only those records' rows (each byte-identical to the public file's).
# No reference and no software/ helpers. The inputs come packed in input.tar.gz, one file in the
# asset dataset instead of 84,000, and are unpacked from a bind mount in the same RUN that sets
# owners, modes and one fixed modification time for every entry of the task directory, so the
# rewritten files do not stand out by their date and the 2.8 GB of records are not copied into a
# second layer. Owned by the agent; directories 0755 and files 0644.
ARG BASE=/media/user/data/agenthle/health_medicine/ecg_rhythm_conduction_ptbxl/ptbxl_2263
RUN --mount=type=bind,source=assets/ptbxl_2263/input.tar.gz,target=/tmp/input.tar.gz \
    --mount=type=bind,source=overrides/input,target=/tmp/overrides \
    install -d -m 0755 ${BASE} ${BASE}/input \
    && tar -C ${BASE}/input -xzf /tmp/input.tar.gz \
    && cp /tmp/overrides/record_ids.csv /tmp/overrides/template_output.csv /tmp/overrides/label_codebook.csv ${BASE}/input/ \
    && printf '%s\n' \
        "02b34e0f6c8ccdbf34d5d1308ded16d4a372936285e7fbcee6bafda31de38da0  ${BASE}/input/record_ids.csv" \
        "cd9d26ead8bd7dbf463eb2a95ee1cdaade5fd8855ab8f86061b762ce0c329acb  ${BASE}/input/template_output.csv" \
        "02e04842d1161413df1fe1aa5311efa97a92372c95625c7bd1c03a33f3bb4990  ${BASE}/input/label_codebook.csv" \
        "9d9339b507c5af3068d8a16bd4be49e6ee59547754dfbacf1e5d474e089e15b5  ${BASE}/input/training/ptbxl_database.csv" \
        "ad05b0b1fcae83bb1230755ad9cfc7c96f303feddc08a4a9ad5bdc9ca63bac8f  ${BASE}/input/training/scp_statements.csv" \
        "9a78e7f22742dde9f66ae235ec793ba2212019dc4d0ced75c4da09ced0b35fb2  ${BASE}/input/training/LICENSE.txt" \
        | sha256sum -c --quiet - \
    && [ "$(cd ${BASE}/input && find records training -type f | LC_ALL=C sort | xargs cat | sha256sum | cut -d' ' -f1)" = 959442fa45f9c7583700dbf51261e715073b4ca4a375e90c3ff125f11b66c57a ] \
    && [ "$(find ${BASE}/input/records -type f | wc -l)" = 2234 ] \
    && [ "$(find ${BASE}/input/training -type f | wc -l)" = 81947 ] \
    && [ "$(find ${BASE}/input -maxdepth 1 -type f | wc -l)" = 3 ] \
    && test -z "$(find /media/user/data -iname 'reference*' -o -iname '*gold*')" \
    && install -d ${BASE}/output \
    && find ${BASE} -type d -exec chmod 0755 {} + \
    && find ${BASE} -type f -exec chmod 0644 {} + \
    && chown -R user:user ${BASE} \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/health_medicine \
        /media/user/data/agenthle/health_medicine/ecg_rhythm_conduction_ptbxl \
    && chmod 0755 /media/user /media/user/data /media/user/data/agenthle \
        /media/user/data/agenthle/health_medicine /media/user/data/agenthle/health_medicine/ecg_rhythm_conduction_ptbxl \
    && find ${BASE} -exec touch -h -d @1793059200 {} + \
    && test "$(find ${BASE} -printf '%T@\n' | sort -u)" = 1793059200.0000000000

# Build check, as the agent with a scratch HOME: the packages import at their versions and use 4
# threads, wfdb reads a test record and a training record at both rates, NeuroKit2 finds R peaks,
# LightGBM, XGBoost and scikit-learn fit, PyTorch trains a step and Matplotlib saves a figure. It
# leaves nothing behind and changes no date in the task directory.
COPY smoke_test.py /tmp/smoke/smoke_test.py
RUN smoke=$(mktemp -d) && chown user:user "$smoke" && chmod -R a+rX /tmp/smoke \
    && runuser -u user -- env HOME="$smoke" MPLCONFIGDIR="$smoke/mpl" python /tmp/smoke/smoke_test.py ${BASE} \
    && rm -rf "$smoke" /tmp/smoke \
    && test -z "$(find ${BASE}/output -mindepth 1)" \
    && test "$(find ${BASE} -printf '%T@\n' | sort -u)" = 1793059200.0000000000 \
    && test -z "$(find /home/user ! -user user)"
