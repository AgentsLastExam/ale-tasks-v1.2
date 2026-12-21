FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

RUN apt-get update \
    && apt-get install -y --no-install-recommends libreoffice-calc fonts-crosextra-carlito \
    && rm -rf /var/lib/apt/lists/*

# The scorer's libraries at the versions v1.1's evaluator locked (rdi-berkeley/agents-last-exam
# 2e91edd uv.lock): openpyxl reads the workbook, formulas recomputes its formulas.
RUN python3 -m pip install --no-cache-dir \
        openpyxl==3.1.5 et-xmlfile==2.0.0 numpy==2.5.4 scipy==1.18.1 formulas==1.3.4 \
        schedula==1.6.15 regex==2026.9.29 numpy-financial==1.0.0 python-dateutil==2.9.0.post0 \
        six==1.17.0 click==8.5.0 tqdm==4.70.1 PyMuPDF==1.28.2 \
    && python3 -c "import formulas, openpyxl; print(formulas.__version__, openpyxl.__version__)"
