#!/usr/bin/env bash
set -euo pipefail
output=/home/user/atwood_2022_measles_vaccine_reproduction/base/output
mkdir -p "$output"
cp ./*.py "$output/"
cd /home/user/atwood_2022_measles_vaccine_reproduction/base
software/unzip -q input/replication_package.zip -d output/archive
software/python output/inspect_materials.py > output/inspect.log
pdftoppm -f 18 -l 18 -r 300 -singlefile -png input/paper.pdf output/paper_evidence/table2_highres
OMP_THREAD_LIMIT=1 tesseract output/paper_evidence/table2_highres.png output/paper_evidence/table2_highres --psm 6
OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 software/python output/derive_coefficients.py
/opt/cua-server/.venv/bin/python output/build_report.py
