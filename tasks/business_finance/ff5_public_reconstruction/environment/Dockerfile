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

# The Task's runtime in the system Python, since PyPI is not reachable: v1.1's runtime lock
# (pandas 2.2.3, NumPy 2.2.6, statsmodels 0.14.5, beautifulsoup4 4.13.4, lxml 5.3.0,
# requests 2.32.3) with yfinance 1.8.0 and curl_cffi 0.17.0 instead of the lock's yfinance
# 0.2.55 (Yahoo answers plain HTTP clients with 429; curl_cffi's browser impersonation is how
# yfinance reaches it), and pyarrow, SciPy and Matplotlib, which v1.1 runs imported. Every
# resolved dependency is pinned.
RUN python -m pip install --no-cache-dir \
        pandas==2.2.3 numpy==2.2.6 statsmodels==0.14.5 scipy==1.15.3 patsy==1.0.3 \
        beautifulsoup4==4.13.4 soupsieve==4.1.2 lxml==5.3.0 \
        requests==2.32.3 urllib3==2.8.0 certifi==2026.10.23 charset-normalizer==3.5.2 idna==3.20 \
        yfinance==1.8.0 curl_cffi==0.17.0 cffi==2.1.1 pycparser==3.12 peewee==4.5.3 \
        platformdirs==4.14.7 protobuf==7.36.2 websockets==17.4 \
        pyarrow==26.0.1 matplotlib==3.11.2 contourpy==1.4.0 cycler==0.12.1 fonttools==4.68.0 \
        kiwisolver==1.5.1 pillow==11.3.0 pyparsing==3.3.3 packaging==26.3 \
        python-dateutil==4.0.0 pytz==2026.6 tzdata==2026.6 six==1.17.0 typing_extensions==4.16.0

# The v1.1 task directory: an empty output/ owned by the agent. v1.1's input/ held only the
# prompt, an allowlist manifest, a packaging README and a uv runtime manifest, and software/
# held browser, python and uv wrappers; the instruction now carries the method and the rules,
# and the runtime is preinstalled.
ARG BASE=/media/user/data/agenthle/business_finance/ff5_public_reconstruction/base
RUN install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/business_finance \
        /media/user/data/agenthle/business_finance/ff5_public_reconstruction ${BASE}

COPY smoke_test.py /tmp/smoke_test.py
RUN HOME=/tmp/smoke-home python /tmp/smoke_test.py && rm -rf /tmp/smoke_test.py /tmp/smoke-home
