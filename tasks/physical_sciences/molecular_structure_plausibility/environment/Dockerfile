FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# ---- common tools: identical in every v1.1 Linux Task, so Docker builds them once ----
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        file unzip zip p7zip-full xz-utils bzip2 jq bc ripgrep tree sqlite3 poppler-utils \
        xdotool wmctrl xxd time \
    && rm -rf /var/lib/apt/lists/* \
    && ln -s /opt/python/bin/python3 /usr/local/bin/python \
    && ln -s /opt/python/bin/pip3 /usr/local/bin/pip \
    && chown -R root:root /usr/local
# ---- end of the common tools ----

# The Task's own runtime: v1.1's input/runtime_env/uv.lock (RDKit 2025.9.6, NumPy 2.4.4,
# SciPy 1.17.1, Pillow 12.2.0) in the system Python, where v1.1 had `uv sync --frozen` download
# it (30 of 31 traced v1.1 runs did). No uv: offline it would only fail. Beside it the quantum
# chemistry packages six of v1.1's ten full-score runs installed over the network to relax
# structures, at the versions they got: tblite 0.7.0 (GFN2-xTB), ASE 3.29.0, PySCF 2.14.0 and
# geomeTRIC 1.1.1, with their dependencies at the versions v1.1's installs recorded where they
# did (contourpy 1.3.3, fonttools 4.67.0, matplotlib 3.11.2, networkx 3.6.1, pycparser 3.0,
# pyparsing 3.3.3, python-dateutil 2.9.0.post0, setuptools 84.0.0, typing-extensions 4.16.0).
RUN python -m pip install --no-cache-dir \
        rdkit==2025.9.6 numpy==2.4.4 scipy==1.17.1 pillow==12.2.0 \
        tblite==0.7.0 ase==3.29.0 pyscf==2.14.0 geometric==1.1.1 \
        cffi==2.1.1 pycparser==3.0 h5py==3.16.0 networkx==3.6.1 setuptools==84.0.0 \
        matplotlib==3.11.2 contourpy==1.3.3 cycler==0.12.1 fonttools==4.67.0 kiwisolver==1.5.1 \
        packaging==26.3 pyparsing==3.3.3 python-dateutil==2.9.0.post0 six==1.17.0 \
        typing-extensions==4.16.0 \
    && python -m pip check \
    && for tool in ase geometric-optimize geometric-neb; do ln -s /opt/python/bin/$tool /usr/local/bin/$tool; done \
    && chown -R root:root /usr/local

# The v1.1 task directory, owned by the agent: input/ from the v1.1 data release, with key
# structures rewritten (overrides/input/xyz_files) because each carried a mark of its construction
# that no other input shares: 136273.xyz with four-decimal coordinates (v1.1 had 0.000 and 0.00);
# 167716015, 527440 and 57202488 with their atom lines in the order the other 51 files use, each
# label keeping its coordinates; 121331744 and 57202488 moved rigidly back onto PubChem's frame
# (heavy-atom centroid at the origin, principal axes along x, y, z), which their edits had
# shifted. 136273 keeps v1.1's exactly-zero z, and the eight other planar files are written with
# z exactly 0 too (they move by at most 0.0004 A), so an all-zero z column marks nine files.
# Every file and directory then gets one timestamp, the one v1.1's VM showed for all inputs
# (2026-05-23 11:26 UTC): COPY keeps each source file's, which marked the rewritten files.
# software/README.txt now points at the installed Python. v1.1's encrypted reference archive is
# not staged.
ARG BASE=/media/user/data/agenthle/physical_sciences/molecular_structure_plausibility/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN chmod -R u=rwX,go=rX ${BASE} \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/physical_sciences \
        /media/user/data/agenthle/physical_sciences/molecular_structure_plausibility ${BASE} \
    && find ${BASE} -exec touch -h -d @1779535560 {} +

# Build checks, as the agent with a scratch HOME. check_inputs.py: the staged structures are
# v1.1's (the nine planar files' z within 0.0005 A, 121331744 and 57202488 up to their rigid
# move), written one way, in one atom order, in PubChem's frame and with one timestamp, and the
# allene is still coplanar and still relaxes by more than 40 kcal/mol under GFN2-xTB.
# smoke_test.sh: versions, RDKit bond perception, a GFN2-xTB relaxation through ASE, a PySCF
# optimisation through geomeTRIC. Nothing is left in /home/user.
COPY assets/base/input/xyz_files/ /tmp/v11-xyz/
COPY check_inputs.py smoke_test.sh /tmp/
RUN runuser -u user -- env HOME=/tmp/smoke-home OMP_NUM_THREADS=4 python /tmp/check_inputs.py /tmp/v11-xyz ${BASE}/input/xyz_files \
    && runuser -u user -- env HOME=/tmp/smoke-home OMP_NUM_THREADS=4 bash /tmp/smoke_test.sh ${BASE} \
    && rm -rf /tmp/v11-xyz /tmp/check_inputs.py /tmp/smoke_test.sh /tmp/smoke-home \
    && test -z "$(find /home/user ! -user user)"
