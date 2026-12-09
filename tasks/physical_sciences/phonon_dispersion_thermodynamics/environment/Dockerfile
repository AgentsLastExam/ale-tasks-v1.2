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


# NumPy and SciPy, the specification's only dependencies, come with the standard packages above.
# No phonon or materials-science framework is installed: the specification forbids them.

# The v1.1 task directory: problem_spec.md, corrected (overrides/), directories 0755 and files
# 0644. v1.1's runtime_env/ (a uv project that needed the network) and software/README.txt are
# left out.
ARG BASE=/media/user/data/agenthle/physical_sciences/phonon_dispersion_thermodynamics/base
COPY --chown=user:user overrides/ ${BASE}/
RUN chmod -R u=rwX,go=rX ${BASE} \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/physical_sciences \
        /media/user/data/agenthle/physical_sciences/phonon_dispersion_thermodynamics ${BASE}
