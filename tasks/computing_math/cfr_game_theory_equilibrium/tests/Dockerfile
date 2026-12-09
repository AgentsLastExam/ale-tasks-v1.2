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

# The agent's runtime, installed as environment/Dockerfile installs it: the Task's locked NumPy
# 1.26.4 in the base's /opt/python 3.12. The scorer uses it (the version its best responses were
# checked with against an independent implementation), and tests/verify.py replays the agent's
# tier3_solver.py in it, so a deterministic solver reproduces its run bit for bit.
RUN python -m pip install --no-cache-dir numpy==1.26.4

# The account tests/verify.py replays tier3_solver.py under (tests/isolation.py): no home, no login
# shell, no group but its own.
RUN useradd --system --user-group --no-create-home --home-dir /nonexistent \
        --shell /usr/sbin/nologin cfrreplay
