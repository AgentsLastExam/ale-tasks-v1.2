FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# ---- common tools: identical in every v1.1 Linux Task, so Docker builds them once ----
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

# What the codebase's correlation pipeline imports (main.py, draw_plot.py, hier.py,
# create_hierarchy.py, utils/), offline: CPU-only PyTorch 2.11.0, the version v1.1's VM had, which
# loads the torch.save cache ICML_dict_result_metric_dict; scikit-learn, statsmodels 0.14.6,
# seaborn and tqdm, which v1.1's VM also had; networkx (hier.py); and ml_collections (main.py),
# which v1.1's VM lacked and 7 of its runs installed from the network. No timm, open_clip, CLIP or
# torchvision: only inference on the OOD images needs them, and the images are not part of the Task.
RUN python -m pip install --no-cache-dir \
        --index-url https://download.pytorch.org/whl/cpu --extra-index-url https://pypi.org/simple \
        torch==2.11.0+cpu jinja2==3.1.6 markupsafe==3.0.4 filelock==4.3.0 fsspec==2026.9.0 \
        mpmath==1.3.0 networkx==3.7 setuptools==81.0.0 sympy==1.14.0 typing-extensions==4.16.0 \
    && python -m pip install --no-cache-dir \
        scikit-learn==1.9.1 joblib==1.6.0 threadpoolctl==3.8.0 narwhals==2.29.0 cloudpickle==3.1.3 \
        statsmodels==0.14.6 patsy==1.0.2 seaborn==0.13.2 tqdm==4.70.1 \
        ml-collections==1.1.0 absl-py==2.5.1 \
    && python -m pip check

# The packages' command-line tools (torchrun, f2py, tqdm, ...) live in /opt/python/bin, which is
# not on the agent's PATH; link each one that /usr/local/bin does not already have.
RUN for f in /opt/python/bin/*; do n=$(basename "$f"); [ -e "/usr/local/bin/$n" ] || ln -s "$f" "/usr/local/bin/$n"; done

# The v1.1 task directory, owned by the agent: paper.pdf from the v1.1 data release, codebase.zip
# without the authors' committed run outputs (logger.txt, coefficient_metric_dict_ICML_dict and
# results/, which hold Table 2's cells; every other entry byte for byte as released), and the
# overrides: README.md without the download sentence and the label field, naming Table 11, and
# software/python, which runs the system Python (v1.1's was a 0644 wrapper around a Python 3.10
# venv holding only pip). v1.1's software/.venv and its encrypted reference archive are not
# staged. Every staged file and directory gets one fixed mtime, so no input stands out as rewritten.
ARG BASE=/media/user/data/agenthle/computing_math/paper_reproduction_instance_1/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN install -d -o user -g user ${BASE}/output \
    && find ${BASE} -type d -exec chmod 0755 {} + \
    && find ${BASE} -type f -exec chmod 0644 {} + \
    && chmod 0755 ${BASE}/software/python \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/computing_math \
        /media/user/data/agenthle/computing_math/paper_reproduction_instance_1 ${BASE} \
    && printf '%s\n' \
        "53adc76a3a221f1c418ead5cff804aa3d11ea2e2167c0cfb98dc1a84e4dfa5c7  ${BASE}/input/paper.pdf" \
        "ae03ed8141572dd01362f22134a41360c92bd803c8424c0a382a48c97d53919d  ${BASE}/input/codebase.zip" \
        | sha256sum -c - \
    && find ${BASE} -exec touch -h -d @1793059200 {} + \
    && test "$(find ${BASE} -printf '%T@\n' | sort -u)" = 1793059200.0000000000

# Build check, as the agent with a scratch HOME: package versions, software/python, the archive
# without the committed outputs, the codebase's own modules importing (main.py's chain included),
# the cache loading with torch and one correlation through draw_plot.compute_correlation, and
# pdftotext on the paper. It leaves nothing in /home/user.
COPY smoke_test.py /tmp/smoke_test.py
RUN install -d -o user -g user /tmp/smoke-home \
    && su user -s /bin/sh -c "cd /tmp/smoke-home && HOME=/tmp/smoke-home python /tmp/smoke_test.py ${BASE}" \
    && rm -rf /tmp/smoke-home /tmp/smoke_test.py \
    && test -z "$(find /home/user ! -user user)"
