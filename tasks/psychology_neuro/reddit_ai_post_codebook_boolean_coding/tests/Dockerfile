FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# The scorer reads the workbook with openpyxl 3.1.5 (v1.1's version, and the agent's); defusedxml,
# which openpyxl then parses every part with, refuses entity declarations in the agent's XML.
RUN python3 -m pip install --no-cache-dir openpyxl==3.1.5 et-xmlfile==2.0.0 defusedxml==0.7.1 \
    && python3 -c "import openpyxl, openpyxl.xml; assert openpyxl.xml.DEFUSEDXML; print(openpyxl.__version__)"
