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

# The Task's own runtime in the system Python: input/uv.lock's pins (pandas 3.0.2, numpy 2.4.4,
# openpyxl 3.1.5 and their dependencies), which v1.1's bootstrap would have installed with uv over
# the network, plus lxml (one v1.1 run parsed the XML with it) and networkx 3.4.2 (in v1.1's VM).
# None of them computes sections or indices.
RUN python -m pip install --no-cache-dir \
        numpy==2.4.4 pandas==3.0.2 openpyxl==3.1.5 et-xmlfile==2.0.0 \
        python-dateutil==2.9.0.post0 six==1.17.0 tzdata==2026.1 \
        lxml==6.0.2 networkx==3.4.2

# Numerical libraries use the 4 CPUs the Task declares, not the host's cores.
ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4

# The v1.1 task directory: input/ from the v1.1 data release (assets/), unchanged (the XML, the
# SVG, params.json and the two manifests), and an empty output/. v1.1's software/bootstrap_uv_env.sh
# (uv sync over the network into input/) and reference.7z are left out. Owned by the agent,
# directories 0755 and files 0644.
ARG BASE=/media/user/data/agenthle/engineering/power_10kv_feeder_reliability_001/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
RUN chmod -R u=rwX,go=rX ${BASE} \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/engineering \
        /media/user/data/agenthle/engineering/power_10kv_feeder_reliability_001 ${BASE}

# Build check, as the agent with a scratch HOME: the pinned packages import at their versions, and
# lxml and pandas read the staged inputs.
RUN smoke=$(mktemp -d) && chown user:user "$smoke" \
    && runuser -u user -- env HOME="$smoke" python3 -c "import sys, json, lxml.etree as E, networkx, numpy, openpyxl, pandas; \
v = {'numpy': numpy.__version__, 'pandas': pandas.__version__, 'openpyxl': openpyxl.__version__, 'networkx': networkx.__version__, 'lxml': E.__version__}; \
assert v == {'numpy': '2.4.4', 'pandas': '3.0.2', 'openpyxl': '3.1.5', 'networkx': '3.4.2', 'lxml': '6.0.2'}, v; \
root = E.parse(sys.argv[1] + '/gis.null.xml').getroot(); \
params = pandas.json_normalize(json.load(open(sys.argv[1] + '/params.json'))); \
print('python', sys.version.split()[0], v, len(root), 'XML elements,', params.shape[1], 'parameters')" ${BASE}/input \
    && rm -rf "$smoke"
