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

# The Task's own runtime: v1.1's input/runtime_env/uv.lock installed into the system Python
# (pandas 2.3.3, pyarrow 16.1.0, PyYAML 6.0.3 and their dependencies). v1.1 had the agent build
# it with `uv sync`, which needs the network; uv is not installed.
RUN python -m pip install --no-cache-dir \
        pandas==2.3.3 pyarrow==16.1.0 pyyaml==6.0.3 numpy==2.4.4 \
        python-dateutil==2.9.0.post0 pytz==2026.1.post1 six==1.17.0 tzdata==2026.1

# The v1.1 task directory: input/ from the v1.1 data release, owned by the agent, with this
# rebuild's inputs on top (overrides/): unified_profiles.parquet with has_cart_abandonment, which
# AUD-005's definition uses, its data_dictionary.tsv row, and the brief with the SMS and push copy.
# v1.1's input/runtime_env/ (the uv manifest) and software/README.txt are left out.
ARG BASE=/media/user/data/agenthle/business_finance/digital_marketing_audience_segmentation_1/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN chmod -R u=rwX,go=rX ${BASE} \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/business_finance \
        /media/user/data/agenthle/business_finance/digital_marketing_audience_segmentation_1 ${BASE}

# Smoke test with a scratch HOME: the libraries import and read the profiles offline.
RUN HOME=/tmp/smoke-home python -c "import sys, pandas, pyarrow, yaml; \
df = pandas.read_parquet(sys.argv[1] + '/input/unified_profiles.parquet'); \
assert df.shape == (10000, 26) and 'has_cart_abandonment' in df, df.shape; \
yaml.safe_load(open(sys.argv[1] + '/input/governance_policies.yaml')); \
print(sys.version.split()[0], 'pandas', pandas.__version__, 'pyarrow', pyarrow.__version__, 'PyYAML', yaml.__version__)" ${BASE} \
    && rm -rf /tmp/smoke-home
