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

# The task's runtime in the system Python: every package of v1.1's input/runtime_env/uv.lock at
# its locked version (NumPy 2.4.4, SciPy 1.17.1, Astropy 7.2.0, Photutils 3.0.0 and their four
# dependencies), plus Pillow 11.3.0, six 1.17.0 and python-xlib 0.33, which the base image's
# /opt/python carried up to 0.1.1 (the accepted runs had them) and 0.1.3 no longer ships.
# v1.1's software/python_with_task_deps.sh built a uv environment of the same lock on first use,
# which needed the network. Astropy's FITS command-line tools go on PATH.
RUN python -m pip install --no-cache-dir \
        numpy==2.4.4 scipy==1.17.1 astropy==7.2.0 photutils==3.0.0 pyerfa==2.0.1.5 \
        astropy-iers-data==0.2026.4.20.0.58.15 PyYAML==6.0.3 packaging==26.1 \
        pillow==11.3.0 six==1.17.0 python-xlib==0.33 \
    && python -m pip check \
    && for tool in fitsheader fitsinfo fitsdiff fitscheck; do ln -s /opt/python/bin/$tool /usr/local/bin/$tool; done \
    && chown -R root:root /usr/local

# Numerical libraries use the 4 CPUs the Task declares, not the Host's cores that
# os.cpu_count() reports (an OpenBLAS pool of 128 threads under a 2-CPU quota made one v1.1
# reducer take 30 minutes instead of 98 s).
ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4

# The verifier runs on this image and runs the submitted output/reduce_visit.py as this account.
RUN useradd --system --user-group --no-create-home --home-dir /nonexistent \
        --shell /usr/sbin/nologin reducer

# The v1.1 task directory: input/ from the v1.1 data release (assets/, without runtime_env's
# pyproject.toml and uv.lock) with the SHIFTX/SHIFTY cards of the visible FLT files blanked
# (blank_shift_keywords.py), the corrected TASK_PROMPT.md and the rewritten
# software/python_with_task_deps.sh (overrides/), and an empty output/. Owned by the agent;
# directories and the wrapper 0755, files 0644; every entry at one fixed time (2026-10-27 00:00
# UTC) so no edited input stands out by its date.
ARG BASE=/media/user/data/agenthle/physical_sciences/hst_acs_wfc_visit_reduction/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
COPY blank_shift_keywords.py /tmp/blank_shift_keywords.py
RUN python /tmp/blank_shift_keywords.py ${BASE}/input/acs_visit_f606w_lockman/exposures/*_flt.fits \
    && rm /tmp/blank_shift_keywords.py \
    && cd ${BASE}/input && printf '%s\n' \
        "12bb03e70d16e45f03bc71e6e4d3f96cbfbf0a4cc8d3fc2822d63aa248d87f40  acs_visit_f606w_lockman/exposures/acs_visit_f606w_lockman_j01_flt.fits" \
        "d235d0aa3688c8e1a7932c1bd675c835ce94e928eb4f01de1e1f0b3a43056ecb  acs_visit_f606w_lockman/exposures/acs_visit_f606w_lockman_j02_flt.fits" \
        "e11418b414e3cd682e8e86452c775d92928e9c07d350f20872d065628722806b  acs_visit_f606w_lockman/exposures/acs_visit_f606w_lockman_j03_flt.fits" \
        "41c2e248488d47d5a97f6d5c4161217ef45a211d648bc62923dcc6baf492be54  acs_visit_f606w_lockman/exposures/acs_visit_f606w_lockman_j04_flt.fits" \
        "b5d6e919ed7b29dffc78491d6ae8a76f4e2f445dadbc4055d0dcac708a82e7a8  acs_visit_f606w_lockman/README_VISIT.md" \
        "16f32bfdbc4554dfcd21d81f9694fb98a2fbd08cd151bee89462105276676ab1  acs_visit_f606w_lockman/calibration_reference/acs_reference_context.json" \
        "d61947a8cc44f0200936425df9e4a34f1ec051a1501980bcc2ec1a06e96636e0  acs_visit_f606w_lockman/dq/acs_visit_f606w_lockman_j01_dq.csv" \
        "d379e3768e7af3da50f20fff8cf28fc0c053743cdc0095e1e0fd13af886f81d9  acs_visit_f606w_lockman/dq/acs_visit_f606w_lockman_j02_dq.csv" \
        "b5ebfc0f1b40b6128a8a82a51a9df18c1699d9f9a2e06f186766ef652ed4eaf1  acs_visit_f606w_lockman/dq/acs_visit_f606w_lockman_j03_dq.csv" \
        "8ca23f14c99ea2f462afe1fac14b20b62090965ced5021c59c9b7aef154c3f52  acs_visit_f606w_lockman/dq/acs_visit_f606w_lockman_j04_dq.csv" \
        "daab11610543bf13898e74d76ad90240f8a554d558a265f6eff2c562cc475b3b  acs_visit_f606w_lockman/reference_catalogs/gaia_seed.csv" \
        "587cd3a04e468198ea0c72d6c4bba345e0aca81cef6d4546948c9c5ff310ca9c  acs_visit_f606w_lockman/visit_asn.csv" \
        "0cf39cc4440bc68d3fee06f6d82e1841f07760bf8f033a4c3d802966a6f33699  starter_project/README.md" \
        "c1e6e2aaf7d2d8fd850a131e32524964352e0eb7084c696c3b3b9cdc6db1ba09  starter_project/reduce_visit.py" \
        "4ddc9fac6812009f664a46c80b8fd573c9f2bcc4ac391cca9531ca94cd432e63  starter_project/requirements.txt" \
        | sha256sum -c - \
    && test ! -e ${BASE}/input/runtime_env \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/physical_sciences \
        /media/user/data/agenthle/physical_sciences/hst_acs_wfc_visit_reduction ${BASE} \
    && chmod 0755 /media/user /media/user/data /media/user/data/agenthle \
        /media/user/data/agenthle/physical_sciences \
        /media/user/data/agenthle/physical_sciences/hst_acs_wfc_visit_reduction \
    && find ${BASE} -type d -exec chmod 0755 {} + \
    && find ${BASE} -type f -exec chmod 0644 {} + \
    && chmod 0755 ${BASE}/software/python_with_task_deps.sh \
    && find /media/user/data/agenthle -exec touch -h -d @1793059200 {} +

COPY smoke_test.sh /tmp/smoke_test.sh
RUN smoke=$(mktemp -d) && chown user:user "$smoke" \
    && runuser -u user -- env HOME="$smoke" bash /tmp/smoke_test.sh ${BASE} \
    && rm -rf "$smoke" /tmp/smoke_test.sh \
    && find ${BASE} -name __pycache__ -prune -exec rm -rf {} + \
    && test -z "$(find /home/user ! -user user)"
