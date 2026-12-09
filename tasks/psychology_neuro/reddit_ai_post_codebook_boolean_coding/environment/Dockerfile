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

# The libraries v1.1 runs read the codebook and wrote the workbook with: PyMuPDF 1.27.2.2 (17 v1.1
# configurations imported fitz, from the VM's user site), pypdf 6.10.2 (the VM's user site) and
# lxml 6.0.2 (the VM's Python), XlsxWriter 3.2.9 (the VM's Python), and pdfplumber 0.11.10 with
# pdfminer.six and pypdfium2 at the versions v1.1 runs installed online. Their command-line
# tools are linked onto the agent's PATH (pip puts them in /opt/python/bin, which is not on it).
RUN python -m pip install --no-cache-dir \
        pymupdf==1.27.2.2 pypdf==6.10.2 lxml==6.0.2 XlsxWriter==3.2.9 \
        pdfplumber==0.11.10 pdfminer.six==20260107 pypdfium2==5.14.0 \
        charset-normalizer==3.5.3 cryptography==50.0.2 cffi==2.1.1 pycparser==3.12 pillow==13.0.0 \
    && for tool in pymupdf pdfplumber pdf2txt.py dumppdf.py; do \
         ln -s /opt/python/bin/$tool /usr/local/bin/$tool; done

# LibreOffice Calc (Ubuntu 22.04's 7.3.7, with its GTK 3 front end) for the workbook; Evince, the
# base desktop's document viewer and its handler for PDF files, shows the codebook (v1.1 opened
# it in Edge). Not pinned: Ubuntu's update pocket keeps only its latest release.
RUN apt-get update \
    && apt-get install -y --no-install-recommends libreoffice-calc libreoffice-gtk3 \
    && rm -rf /var/lib/apt/lists/*

# The agent's LibreOffice profile: first run done, tip of the day off, what's-new notice seen for
# 7.3, and autorecovery off, so no Document Recovery dialog follows a killed soffice (the
# env_gui_check case shows the tip with a fresh profile and none with this one).
RUN install -d -o user -g user /home/user/.config /home/user/.config/libreoffice \
        /home/user/.config/libreoffice/4 /home/user/.config/libreoffice/4/user \
    && printf '%s\n' '<?xml version="1.0" encoding="UTF-8"?>' \
        '<oor:items xmlns:oor="http://openoffice.org/2001/registry" xmlns:xs="http://www.w3.org/2001/XMLSchema" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">' \
        '<item oor:path="/org.openoffice.Office.Common/Misc"><prop oor:name="FirstRun" oor:op="fuse"><value>false</value></prop></item>' \
        '<item oor:path="/org.openoffice.Office.Common/Misc"><prop oor:name="ShowTipOfTheDay" oor:op="fuse"><value>false</value></prop></item>' \
        '<item oor:path="/org.openoffice.Setup/Product"><prop oor:name="ooSetupLastVersion" oor:op="fuse"><value>7.3</value></prop></item>' \
        '<item oor:path="/org.openoffice.Office.Recovery/RecoveryInfo"><prop oor:name="Enabled" oor:op="fuse"><value>false</value></prop></item>' \
        '<item oor:path="/org.openoffice.Office.Recovery/AutoSave"><prop oor:name="Enabled" oor:op="fuse"><value>false</value></prop></item>' \
        '</oor:items>' > /home/user/.config/libreoffice/4/user/registrymodifications.xcu \
    && chown user:user /home/user/.config/libreoffice/4/user/registrymodifications.xcu

ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4

# The v1.1 task directory, owned by the agent: input/ from v1.1's data release, with this
# rebuild's overrides: the dataset workbook without its author property and the data collector's
# comment on A47, and with Z1 in the codebook's wording ("results in onset of symptoms" where v1.1
# said "has lead to worsening symptoms"); task_prompt.md with this machine's paths (v1.1's named
# E:\agenthle\psychology\); software/ with Linux launchers in place of v1.1's .bat files, the
# dataset one opening a temporary copy so that nothing is written under input/. reference.7z is
# not staged. Every file and directory gets one timestamp, v1.1's data snapshot (2026-10-27 00:00
# UTC), since COPY keeps each source's and would mark the rewritten inputs.
ARG BASE=/media/user/data/agenthle/psychology_neuro/reddit_ai_post_codebook_boolean_coding/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
COPY --chown=user:user overrides/ ${BASE}/
RUN chmod -R u=rwX,go=rX ${BASE} \
    && chmod 0755 ${BASE}/software/open_dataset.sh ${BASE}/software/open_codebook.sh \
        ${BASE}/software/open_inputs.sh \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/psychology_neuro \
        /media/user/data/agenthle/psychology_neuro/reddit_ai_post_codebook_boolean_coding ${BASE} \
    && find ${BASE} -exec touch -h -d @1793059200 {} +

# Smoke test, as the agent with a scratch HOME: the libraries import and read the codebook and the
# workbook, LibreOffice converts the workbook headless, and the task files carry one timestamp.
# The desktop applications are checked on the desktop by the env_gui_check calibration case.
COPY --chmod=0755 smoke.sh /tmp/smoke.sh
RUN su user -s /bin/bash -c "/tmp/smoke.sh ${BASE}" && rm /tmp/smoke.sh \
    && test -z "$(find /home/user ! -user user)"
