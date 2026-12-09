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

# The tools of the instruction from Ubuntu 22.04, the versions v1.1's VM ran: BWA 0.7.17, samtools
# and bcftools 1.13, HTSlib 1.13 (bgzip, tabix, htsfile), FastQC 0.11.9, and Picard 2.26.10
# (PicardCommandLine), which six v1.1 runs fetched over the network for native duplication
# metrics. Java is OpenJDK 17, as in v1.1; FastQC's and Picard's packages also pull Ubuntu's
# default JRE 11, and `java` stays 17. bsdextrautils brings `column`, which v1.1's VM had and a v1.1
# run used to lay out its comparison tables.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        openjdk-17-jre-headless bwa=0.7.17-6 samtools=1.13-4 bcftools=1.13-1 tabix=1.13+ds-2build1 \
        fastqc=0.11.9+dfsg-5 picard-tools=2.26.10+dfsg-1 bsdextrautils \
    && rm -rf /var/lib/apt/lists/* \
    && java -version 2>&1 | grep -q 'version "17'

# MultiQC 1.12, v1.1's version, in the one Python (v1.1 ran Ubuntu's package on its system
# Python 3.10); setuptools 80.9.0 provides the pkg_resources it imports. Its console script is
# linked into /usr/local/bin, which goes back to root.
RUN python -m pip install --no-cache-dir \
        multiqc==1.12 setuptools==80.9.0 click==8.5.1 coloredlogs==15.0.1 colormath2==3.0.3 \
        future==1.0.0 humanfriendly==10.0 Jinja2==3.1.6 lzstring==1.0.4 Markdown==3.11.3 \
        markdown-it-py==4.3.0 MarkupSafe==3.0.4 mdurl==0.1.2 networkx==3.7 Pygments==2.21.0 \
        requests==2.34.2 rich==15.0.0 simplejson==4.3.0 spectra==0.1.0 certifi==2026.11.20 \
        charset-normalizer==3.5.3 idna==3.20 urllib3==2.8.0 \
    && ln -s /opt/python/bin/multiqc /usr/local/bin/multiqc \
    && chown -R root:root /usr/local

# The machine has 4 CPUs as a quota, so the host's cores stay visible: OMP_NUM_THREADS also
# makes GNU nproc report 4 (Java sizes itself by the quota already).
ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4

# The v1.1 task directory: input/ from the v1.1 data release (reads, chr17 FASTA, .fai, .dict) and
# an empty output/; v1.1's encrypted reference.7z is left out. Owned by the agent, directories
# 0755 and files 0644.
ARG BASE=/media/user/data/agenthle/life_sciences/WGS_Variant_Calling/base
COPY --chown=user:user assets/base/input/ ${BASE}/input/
RUN chmod -R u=rwX,go=rX ${BASE} \
    && install -d -o user -g user ${BASE}/output \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/life_sciences \
        /media/user/data/agenthle/life_sciences/WGS_Variant_Calling ${BASE}

# Build check, as the agent with a scratch HOME and without the network: every tool's version,
# then a small run of the whole route on the staged data (2,000 read pairs on a 1 Mb slice):
# FastQC, BWA, samtools fixmate/sort/markdup/flagstat, Picard MarkDuplicates, bcftools
# mpileup/call/norm, bgzip/tabix, and MultiQC reading the FastQC zips, flagstat and both
# duplication reports.
COPY smoke_test.sh /tmp/smoke_test.sh
RUN smoke=$(mktemp -d /tmp/wgs-smoke.XXXXXX) && chown user:user "$smoke" \
    && runuser -u user -- env HOME="$smoke" bash /tmp/smoke_test.sh ${BASE} "$smoke" \
    && rm -rf "$smoke" /tmp/smoke_test.sh
