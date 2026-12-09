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

# The Task's own runtime lock (input/runtime_env/uv.lock pins NumPy 1.26.4 and Python < 3.13) in
# the system Python 3.12, which v1.1's uv wrappers downloaded on first use. The standard package
# layer is left out on purpose: its SciPy has scipy.optimize.linprog, which the spec bans, and with
# it tier 1 is one call and the Leduc variant solves exactly by sequence-form LP in 0.2 s.
RUN python -m pip install --no-cache-dir numpy==1.26.4

# The v1.1 task directory, owned by the agent: input/ from the v1.1 data release (problem_spec.md and
# runtime_env/) with this rebuild's problem_spec.md (overrides/), directories 0755 and files 0644,
# and an empty output/. v1.1's software/ (two uv wrappers that needed the network) and reference.7z
# are left out. Every file and directory then gets one timestamp, v1.1's data snapshot (2026-10-27
# 00:00 UTC): COPY keeps each source file's, which would mark the rewritten problem_spec.md.
ARG BASE=/media/user/data/agenthle/computing_math/cfr_game_theory_equilibrium/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN chmod -R u=rwX,go=rX ${BASE} \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/computing_math \
        /media/user/data/agenthle/computing_math/cfr_game_theory_equilibrium ${BASE} \
    && find ${BASE} -exec touch -h -d @1793059200 {} + \
    && test "$(find ${BASE} -printf '%T@\n' | sort -u)" = 1793059200.0000000000

# Smoke test as the agent, from a scratch directory and HOME: python3 is the one Python 3.12 with
# the locked NumPy, the task files are readable, output/ is writable, and a short NumPy
# regret-matching run on tier 1's matrix brackets its value.
COPY smoke_test.py /tmp/smoke_test.py
RUN cd /tmp && runuser -u user -- env HOME=/tmp/smoke-home python3 /tmp/smoke_test.py ${BASE} \
    && rm -rf /tmp/smoke_test.py /tmp/smoke-home \
    && test "$(find ${BASE} -printf '%T@\n' | sort -u)" = 1793059200.0000000000
