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

# Pillow 11.3.0, six 1.17.0 and python-xlib 0.33 came with the base image's /opt/python up to
# 0.1.1, where the accepted runs had them; 0.1.3 no longer ships them, so they are pinned here.
RUN python -m pip install --no-cache-dir pillow==11.3.0 six==1.17.0 python-xlib==0.33 \
    && python -m pip check

# Biopython, which v1.1's task card lists: v1.1's default interpreters lacked it (15 of its runs
# failed to import Bio) and one run used the copy in an unrelated ColabFold venv (1.82). Its only
# dependency is NumPy. No docking or scoring tool (DockQ and the like) is installed.
RUN python -m pip install --no-cache-dir biopython==1.88 \
    && python -m pip check

# Console scripts of the installed packages (f2py, numpy-config, ...) live in /opt/python/bin,
# which is not on the agent's PATH; link each one /usr/local/bin does not already have.
RUN for f in /opt/python/bin/*; do n=$(basename "$f"); [ -e "/usr/local/bin/$n" ] || ln -s "$f" "/usr/local/bin/$n"; done \
    && chown -R root:root /usr/local

# Numerical libraries use the 4 CPUs the Task declares, not the host's cores that a container sees.
ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4

# The v1.1 task directory: input/ from the v1.1 data release, byte for byte (the native 1HVR
# complex, its two chains and the ZDOCK pose archive, whose members keep their owner, date, size
# and order), and an empty output/; v1.1's encrypted reference.7z is left out. The inputs are
# copied from a bind mount in the same RUN that sets owners, modes and one fixed modification time
# for every entry of the task directory, so no file stands out by its date. Owned by the agent;
# directories 0755 and files 0644.
ARG BASE=/media/user/data/agenthle/life_sciences/zdock_hiv_dimer_interface_scoring_v1/base
RUN --mount=type=bind,source=assets/base/input,target=/tmp/stage \
    install -d -m 0755 ${BASE} \
    && cp -r /tmp/stage ${BASE}/input \
    && printf '%s\n' \
        "c8d3f238d3269a66823454d4681b71467b4677a18751ce094047961620b338cb  ${BASE}/input/1HVR.pdb" \
        "449f38bb79efc31fae481459787e2221405239f55cec06835bdf8251c3d57bfb  ${BASE}/input/1HVR_chainA.pdb" \
        "8ccf7b0c97923702f223f681f41ebbe17c192e4779a7e750ca424c299da43142  ${BASE}/input/1HVR_chainB.pdb" \
        "341bc1bec8d5f80c370f2f6468de82e9298ec9305c932f668c0e3b370b6fa0d9  ${BASE}/input/top_preds.tar.gz" \
        | sha256sum -c --quiet - \
    && [ "$(find ${BASE}/input -type f | wc -l)" = 4 ] \
    && test -z "$(find /media/user/data -iname '*reference*')" \
    && install -d ${BASE}/output \
    && find ${BASE} -type d -exec chmod 0755 {} + \
    && find ${BASE} -type f -exec chmod 0644 {} + \
    && chown -R user:user ${BASE} \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/life_sciences \
        /media/user/data/agenthle/life_sciences/zdock_hiv_dimer_interface_scoring_v1 \
    && chmod 0755 /media/user /media/user/data /media/user/data/agenthle \
        /media/user/data/agenthle/life_sciences /media/user/data/agenthle/life_sciences/zdock_hiv_dimer_interface_scoring_v1 \
    && find ${BASE} -exec touch -h -d @1793059200 {} + \
    && test "$(find ${BASE} -printf '%T@\n' | sort -u)" = 1793059200.0000000000

# Build check, as the agent with a scratch HOME: the versions and thread settings,
# the pose archive listed and unpacked with tar and with tarfile, Bio.PDB reading the native and a
# pose (NeighborSearch, Superimposer), NumPy's SVD, SciPy's cKDTree and Rotation, pandas writing a
# CSV and a headless Matplotlib figure. It leaves nothing behind and changes no date in the task
# directory.
COPY smoke_test.py /tmp/smoke/smoke_test.py
RUN smoke=$(mktemp -d) && chown user:user "$smoke" && chmod -R a+rX /tmp/smoke \
    && runuser -u user -- env HOME="$smoke" MPLCONFIGDIR="$smoke/mpl" python /tmp/smoke/smoke_test.py ${BASE} "$smoke" \
    && rm -rf "$smoke" /tmp/smoke \
    && test -z "$(find ${BASE}/output -mindepth 1)" \
    && test "$(find ${BASE} -printf '%T@\n' | sort -u)" = 1793059200.0000000000 \
    && test -z "$(find /home/user ! -user user)"
