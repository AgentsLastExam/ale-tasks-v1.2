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

# The Task's modelling stack in the agent's Python, offline: CPU-only PyTorch 2.11.0 (v1.1's Windows
# VM had torch 2.6.0+cu124, imported in 25 of its 34 configurations), wfdb for the WFDB records
# (missing in 4 configurations), scikit-learn, LightGBM, XGBoost (its CPU-only wheel) and NeuroKit2,
# which v1.1 runs installed over the network, with every dependency pinned; tqdm and seaborn, which
# v1.1 runs imported without installing (v1.1's Linux VM image has both), and psutil, which two v1.1
# runs looked for to watch memory. No Keras, TensorFlow or h5py (v1.1 runs used them only for a
# public checkpoint whose thresholds were tuned on half of this test set) and no ECG model of any
# kind.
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

# The v1.1 task directory with v1.1's 1,386 test records, record_ids.csv, template_output.csv and
# label_codebook.csv unchanged, plus input/training/: PTB-XL 1.0.3 (CC BY 4.0) folds 1-8 complete,
# that is 17,418 records of 15,023 patients, none of whom has a test record (the test records are
# all from folds 9 and 10, which are left out), at 100 Hz and 500 Hz in PTB-XL's own layout, with
# scp_statements.csv, LICENSE.txt and ptbxl_database.csv cut to those records' rows (each
# byte-identical to the public file's). No reference and no software/ helpers. The inputs come
# packed in input.tar.gz, one file in the asset dataset instead of 72,000, and are unpacked from a
# bind mount in the same RUN that sets owners, modes and one fixed modification time for every
# entry of the task directory, so no file stands out by its date and the 2.6 GB of records are not
# copied into a second layer. Owned by the agent; directories 0755 and files 0644.
ARG BASE=/media/user/data/agenthle/health_medicine/ecg_superclass_ptbxl/ptbxl_1386
RUN --mount=type=bind,source=assets/ptbxl_1386/input.tar.gz,target=/tmp/input.tar.gz \
    install -d -m 0755 ${BASE} ${BASE}/input \
    && tar -C ${BASE}/input -xzf /tmp/input.tar.gz \
    && printf '%s\n' \
        "6e89952cb75e5c19e87d99c252c0ab024873cff6f0219d7470910b110eed6de7  ${BASE}/input/record_ids.csv" \
        "8b4229ba7d37d37172d2c3dde3eb4d2df6d2478fecd0635e000cb5b79cc0f0a0  ${BASE}/input/template_output.csv" \
        "6647077a0181ff4d887b54fbed87c8bb464990811bcb443f5bfc7896b878f6f0  ${BASE}/input/label_codebook.csv" \
        "39c065e7b4f60d378abb69966521f3477a306d4b50ed706d93b4f31205285162  ${BASE}/input/training/ptbxl_database.csv" \
        "ad05b0b1fcae83bb1230755ad9cfc7c96f303feddc08a4a9ad5bdc9ca63bac8f  ${BASE}/input/training/scp_statements.csv" \
        "9a78e7f22742dde9f66ae235ec793ba2212019dc4d0ced75c4da09ced0b35fb2  ${BASE}/input/training/LICENSE.txt" \
        | sha256sum -c --quiet - \
    && [ "$(cd ${BASE}/input && find records training -type f | LC_ALL=C sort | xargs cat | sha256sum | cut -d' ' -f1)" = 743151ee3c83784e804cb71f717dcb80fea330f41b2da13a3a1c2d3890b7943f ] \
    && [ "$(find ${BASE}/input/records -type f | wc -l)" = 2772 ] \
    && [ "$(find ${BASE}/input/training -type f | wc -l)" = 69675 ] \
    && test -z "$(find /media/user/data -iname 'reference*' -o -iname '*gold*')" \
    && install -d ${BASE}/output \
    && find ${BASE} -type d -exec chmod 0755 {} + \
    && find ${BASE} -type f -exec chmod 0644 {} + \
    && chown -R user:user ${BASE} \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/health_medicine \
        /media/user/data/agenthle/health_medicine/ecg_superclass_ptbxl \
    && chmod 0755 /media/user /media/user/data /media/user/data/agenthle \
        /media/user/data/agenthle/health_medicine /media/user/data/agenthle/health_medicine/ecg_superclass_ptbxl \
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
