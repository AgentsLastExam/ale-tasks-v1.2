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

# ---- standard Python packages: identical wherever a Task brings no runtime of its own ----
RUN python -m pip install --no-cache-dir \
        numpy==2.5.4 scipy==1.18.1 pandas==3.1.1 matplotlib==3.11.2 openpyxl==3.1.5 pyyaml==6.0.3
# ---- end of the standard Python packages ----

# The chemistry and PDF packages the normal route uses, at the versions v1.1 agents fetched over
# the network for this Task: RDKit (22 of 34 v1.1 configurations installed or asked for it; the
# successful runs used 2026.9.1 and 2026.3.5) with its InChI support, PyMuPDF (`import fitz`,
# present on v1.1's VM and the renderer of most successful runs) and Pillow, which v1.1 runs used
# for crops and molecule grids. Checked as the agent: RDKit parses, canonicalizes and produces an
# InChIKey, and PyMuPDF renders a page of the staged paper.
RUN python -m pip install --no-cache-dir \
        rdkit==2026.9.1 pymupdf==1.28.2 pillow==13.0.0

# The packages' command-line tools (f2py, fitzcli, ...) live in /opt/python/bin, which is not on
# the agent's PATH; link each one that /usr/local/bin does not already have.
RUN for f in /opt/python/bin/*; do n=$(basename "$f"); [ -e "/usr/local/bin/$n" ] || ln -s "$f" "/usr/local/bin/$n"; done \
    && chown -R root:root /usr/local

# The container reports the Host's 128 CPUs to os.cpu_count(), so the thread pools that NumPy's
# BLAS, SciPy and RDKit start are held to the 4 CPUs of v1.1's c4-standard-4.
ENV OMP_NUM_THREADS=4 MKL_NUM_THREADS=4 OPENBLAS_NUM_THREADS=4

# The v1.1 task directory, owned by the agent: input/ holds the staged manuscript, byte for byte
# from the v1.1 data release. v1.1's software/ (a python.bat wrapper and Microsoft Edge and
# Visual Studio Code shortcuts, none of which any run depended on) and its encrypted reference
# archive are left out.
ARG BASE=/media/user/data/agenthle/physical_sciences/lenacapavir_sar_table2_extraction/table2
COPY --chown=user:user assets/table2/ ${BASE}/
# Directories 0755 and files 0644, as environment.md §4 sets them (the release unpacks as 0775/0664).
RUN install -d -o user -g user ${BASE}/output \
    && find ${BASE} -type d -exec chmod 0755 {} + \
    && find ${BASE} -type f -exec chmod 0644 {} + \
    && chown user:user /media/user/data/agenthle /media/user/data/agenthle/physical_sciences \
        /media/user/data/agenthle/physical_sciences/lenacapavir_sar_table2_extraction

# Smoke test, as the agent: the chemistry and PDF stack works, poppler renders page 8 of the
# staged paper, and the page carries Table 2's caption.
USER user
RUN test "$(stat -c %a ${BASE}/input)" = 755 \
    && test "$(stat -c %a ${BASE}/input/source_paper.pdf)" = 644 \
    && python -c "from rdkit import Chem; from rdkit.Chem import Draw; \
m = Chem.MolFromSmiles('NC(=O)c1cc(ccc1F)-c1cccnc1[C@H](Cc1cc(cc(c1)F)F)NC(=O)Cn1nc(c2c1CCCC2)C(F)(F)F'); \
assert Chem.MolToInchiKey(m) == 'ZNPPHDGMXMYTKP-DEOSSOPVSA-N'; \
assert Draw.MolToImage(m).size[0] > 0; \
import fitz, PIL.Image, numpy, scipy, pandas, matplotlib; \
d = fitz.open('${BASE}/input/source_paper.pdf'); assert d.page_count == 23; \
assert 'SAR for R1 Analogs' in d[7].get_text(); \
assert d[7].get_pixmap(matrix=fitz.Matrix(2, 2)).width > 1000" \
    && cd /tmp && pdftoppm -f 8 -l 8 -r 72 -png "${BASE}/input/source_paper.pdf" smoke \
    && pdftotext -f 8 -l 8 "${BASE}/input/source_paper.pdf" - | grep -q 'SAR for R1 Analogs' \
    && python -c "import PIL.Image; assert PIL.Image.open('/tmp/smoke-08.png').size[0] > 400" \
    && rm -f /tmp/smoke-08.png \
    && python -m pip check
USER root
