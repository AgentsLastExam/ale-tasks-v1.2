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

# Tesseract 4.1.1 with its English data, Ubuntu's, which v1.1's VM had: a v1.1 run OCR'd page
# renders to read field labels whose PDF text layer drops letters.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        tesseract-ocr=4.1.1-2.1build1 tesseract-ocr-eng=1:4.00~git30-7274cfa-1.1 \
    && rm -rf /var/lib/apt/lists/*

# The task's runtime in the system Python: v1.1's input/runtime_env/uv.lock exactly (lxml 6.1.0,
# pypdf 6.10.2, pandas 2.3.3 and NumPy 2.4.4 with their dependencies; the lock needs pandas < 3,
# so the standard package set is not used), which v1.1's bootstrap built with uv over the
# network. Pillow (the base's 11.3.0) and fontTools, which v1.1's VM had and runs used to crop
# page renders and inspect the PDFs' fonts. pdftotext, pdfinfo, pdftoppm and pdffonts are
# poppler-utils in the common tools. The command-line tools of these packages are linked onto
# the agent's PATH; os.cpu_count() reports the host's CPUs in a container, so the BLAS/OpenMP
# thread counts are the Task's 4 CPUs.
RUN python -m pip install --no-cache-dir \
        lxml==6.1.0 pypdf==6.10.2 pandas==2.3.3 numpy==2.4.4 \
        python-dateutil==2.9.0.post0 pytz==2026.1.post1 six==1.17.0 tzdata==2026.1 \
        pillow==11.3.0 fonttools==4.68.0 \
    && for tool in f2py numpy-config fonttools pyftmerge pyftsubset ttx; do \
        ln -s /opt/python/bin/$tool /usr/local/bin/$tool; done
ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4

# The v1.1 task directory: input/ from the v1.1 data release, owned by the agent, with this
# rebuild's task_brief.md and output_contract.json (overrides/), directories 0755 and files 0644. v1.1's software/README.txt
# only pointed at the optional runtime manifest and is left out.
ARG BASE=/media/user/data/agenthle/health_medicine/crf_sdtm_mapping_1/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN chmod -R u=rwX,go=rX ${BASE} \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/health_medicine \
        /media/user/data/agenthle/health_medicine/crf_sdtm_mapping_1 ${BASE}

# Build-time check, as the agent with a scratch HOME: the packages import at their versions and
# the Poppler tools read and render the annotated CRF.
COPY smoke_test.sh /tmp/smoke_test.sh
RUN install -d -o user -g user /tmp/smoke-home \
    && runuser -u user -- env HOME=/tmp/smoke-home bash /tmp/smoke_test.sh ${BASE} \
    && rm -rf /tmp/smoke_test.sh /tmp/smoke-home
