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

# No 7z: v1.1's runs used it only to probe the encrypted reference archive, which is not here.
RUN apt-get purge -y p7zip-full p7zip \
    && ! command -v 7z && ! command -v 7za && ! command -v 7zr

# Smokeview needs libGLU, and headless rendering (smokeview -runscript) an X server: xvfb-run.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libglu1-mesa xvfb xauth \
    && rm -rf /var/lib/apt/lists/*

# FDS 6.10.1 and Smokeview 6.10.1 (FDS-6.10.1-0-g12efa16, SMV-6.10.1) from NIST's Linux installer
# (github.com/firemodels/fds release FDS-6.10.1), installed where v1.1's VM had them, with the
# installer's FDS6VARS.sh/SMV6VARS.sh, Documentation/*.pdf and Examples/. The bundled Intel
# runtime libraries are registered with ldconfig, so bin/fds also runs without FDS6VARS.sh;
# fds and smokeview are on PATH as well as in the task's software/.
RUN --mount=type=bind,source=assets/FDS-6.10.1_SMV-6.10.1_lnx.sh,target=/tmp/fds_installer.sh \
    echo "6d39609d4bf7348e1899df98c4cd7826586bddf025db1b4000b681dc629a29b6  /tmp/fds_installer.sh" | sha256sum -c - \
    && printf '\n/opt/fds-smv-6.10.1\nyes\n' | HOME=/root bash /tmp/fds_installer.sh > /tmp/fds_install.log \
    && grep -q "To complete the installation" /tmp/fds_install.log \
    && rm -f /tmp/fds_install.log /tmp/fds_install_*.log \
    && chown -R root:root /opt/fds-smv-6.10.1 \
    && chmod -R u+rwX,go+rX,go-w /opt/fds-smv-6.10.1 \
    && echo /opt/fds-smv-6.10.1/bin/INTEL/lib > /etc/ld.so.conf.d/fds-intel.conf \
    && ldconfig \
    && printf '%s\n' '#!/usr/bin/env bash' 'export FI_PROVIDER_PATH=/opt/fds-smv-6.10.1/bin/INTEL/prov' \
        'export I_MPI_FABRICS=${I_MPI_FABRICS:-shm}' 'exec /opt/fds-smv-6.10.1/bin/fds "$@"' > /usr/local/bin/fds \
    && printf '%s\n' '#!/usr/bin/env bash' 'exec /opt/fds-smv-6.10.1/smvbin/smokeview "$@"' > /usr/local/bin/smokeview \
    && chmod 0755 /usr/local/bin/fds /usr/local/bin/smokeview
# Intel MPI's shared-memory fabric: FDS on one mesh needs no network sockets, so it runs the same
# here and in the verifier, whose seccomp filter refuses them.
ENV FI_PROVIDER_PATH=/opt/fds-smv-6.10.1/bin/INTEL/prov I_MPI_FABRICS=shm

# FDS's OpenMP threads (and any numerical library) use the 4 CPUs the Task declares, not the
# Host's cores that os.cpu_count() reports.
ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4

# The verifier runs on this image and runs the submitted CLI, and FDS set-up on its deck, as
# this account.
RUN useradd --system --user-group --no-create-home --home-dir /nonexistent \
        --shell /usr/sbin/nologin reconstructor

# The v1.1 task directory: input/ and software/ from the v1.1 data release (assets/), the
# rewritten TASK_PROMPT.md copies and the scenario contract (overrides/), and an empty output/.
# Owned by the agent; directories and the software wrappers 0755, files 0644.
ARG BASE=/media/user/data/agenthle/transport_safety/fds_single_compartment_detector_reconstruction/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user assets/base/software/ ${BASE}/software/
COPY --chown=user:user overrides/ ${BASE}/
RUN cd ${BASE} \
    && printf '%s\n' \
        "da9273a489786a02614173c47680ee70a21048fdecfc750f293e9364956c3c7b  input/project/input/visible/detector_datasheets.csv" \
        "a88a4b2694a7fee62a67bb19cc2c1dfab0b71500e68894db49d7e4cd30922476  input/project/input/visible/docs/file_manifest.md" \
        "bd17d65e48ffc7170bb7af343c4e52d5084ba8d7d5bee4cef73b952fb11b9f1d  input/project/input/visible/field_sensor_traces.csv" \
        "bd7401c640a49bdcf71024a7e00df1e7e31c0c6031bbafe14120ce69550a4dff  input/project/input/visible/incident_brief.json" \
        "7cda0724c87729ba962a89fe9066da8d7d6b97f979abf71dabdd56b776f6cecd  input/project/input/visible/partial_fds/compartment_template.fds" \
        "857c5c14f93aafc568d7378e72f90fb3feed3a8c9431047cc95f5a9392405161  input/project/input/visible/room_geometry.json" \
        "0cb6e7f3bb8550fe0ac4192ae32a7b8d4958e5857d9c663630273e16409e77bc  input/project/README.md" \
        "53d2570550fc69d8c234ce426565387ce5a00c60c5223250cb23edcb3405ef6a  input/project/reconstruct_fire_case.py" \
        "370ef400002776e7eeece976e8fe4c966882a74451fb1de279e484274ac633b4  software/fds" \
        "7dbf0663990791d6ab535a6cc53a4bd138435ee8554e345d08f68071a94564bc  software/smokeview" \
        | sha256sum -c - \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/transport_safety \
        /media/user/data/agenthle/transport_safety/fds_single_compartment_detector_reconstruction ${BASE} \
    && chmod 0755 /media/user /media/user/data /media/user/data/agenthle \
        /media/user/data/agenthle/transport_safety \
        /media/user/data/agenthle/transport_safety/fds_single_compartment_detector_reconstruction \
    && find ${BASE} -type d -exec chmod 0755 {} + \
    && find ${BASE} -type f -exec chmod 0644 {} + \
    && chmod 0755 ${BASE}/software/fds ${BASE}/software/smokeview

# Build check, as the agent with a scratch HOME: Python 3.12, FDS and Smokeview print their
# versions, the starter CLI runs, FDS set-up accepts a deck of the visible room, and a 2 s run
# of it completes and is rendered by Smokeview under xvfb.
COPY smoke_test.sh /tmp/smoke_test.sh
RUN smoke=$(mktemp -d) && chown user:user "$smoke" \
    && runuser -u user -- env HOME="$smoke" bash /tmp/smoke_test.sh ${BASE} "$smoke" \
    && rm -rf "$smoke" /tmp/smoke_test.sh \
    && find ${BASE} -name __pycache__ -prune -exec rm -rf {} + \
    && test -z "$(find /home/user ! -user user)"
