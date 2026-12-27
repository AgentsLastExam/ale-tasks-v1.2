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

# The task's runtime in the system Python: v1.1's input/runtime_env lock (eclipse-sumo 1.26.0,
# jsonschema 4.25.1, lxml 6.0.2 and the lock's other packages), which v1.1 made the agent build
# with uv over the network; NumPy and SciPy, which the stock routeSampler.py imports (24 of v1.1's
# 34 configurations hit the missing NumPy); sumolib and traci of the same SUMO release.
RUN python -m pip install --no-cache-dir \
        eclipse-sumo==1.26.0 jsonschema==4.25.1 lxml==6.0.2 attrs==26.1.0 \
        jsonschema-specifications==2025.9.1 referencing==0.37.0 rpds-py==0.30.0 \
        typing-extensions==4.15.0 numpy==2.5.4 scipy==1.18.1 sumolib==1.26.0 traci==1.26.0

# SUMO's programs (sumo, duarouter, netconvert, od2trips, ...) and the scripts of its tools/
# (randomTrips.py, routeSampler.py, assign/duaIterate.py, ...) on PATH as links in /usr/local/bin,
# so every shell finds them (a PATH set in the image is reset by su and login shells); SUMO_HOME
# as SUMO's tools expect it (also set for the agent in task.toml). The wheel's tools are already
# executable with a `python` shebang.
ENV SUMO_HOME=/opt/python/lib/python3.12/site-packages/sumo
RUN for f in ${SUMO_HOME}/bin/* ${SUMO_HOME}/tools/*.py ${SUMO_HOME}/tools/assign/*.py \
        ${SUMO_HOME}/tools/route/*.py ${SUMO_HOME}/tools/detector/*.py ${SUMO_HOME}/tools/district/*.py \
        ${SUMO_HOME}/tools/output/*.py ${SUMO_HOME}/tools/net/*.py; do \
        [ -x "$f" ] && [ ! -e "/usr/local/bin/$(basename "$f")" ] && ln -s "$f" /usr/local/bin/; \
    done; test -L /usr/local/bin/sumo && test -L /usr/local/bin/routeSampler.py

# The v1.1 task directory: input/ with this rebuild's regenerated scenario (assets: new detector
# counts, Bluetooth times, control total and starter routes from secret seeds), owned by the
# agent, with the corrected text files (overrides/). v1.1's software/ uv wrappers and
# input/runtime_env/ needed the network and are left out, as is its reference archive.
ARG BASE=/media/user/data/agenthle/engineering/sumo_urban_am_peak_calibration/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN install -d -o user -g user ${BASE}/output \
    && chmod -R u+rwX,go+rX,go-w ${BASE} \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/engineering \
        /media/user/data/agenthle/engineering/sumo_urban_am_peak_calibration ${BASE}

# Smoke test, as the agent: the programs and tools run from PATH, the Python modules import,
# and the starter network, routes and repaired signal timing simulate.
COPY smoke_test.sh /opt/ale-build/smoke_test.sh
RUN su user -s /bin/bash -c "bash /opt/ale-build/smoke_test.sh ${BASE}/input" \
    && rm -rf /opt/ale-build
