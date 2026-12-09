FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# The scorer is the standard library's XML parser and pyBigWig 0.3.26 (the solver's version; its
# wheel needs NumPy at import) to compute the window's bin means from its own copy of the BigWig.
RUN python3 -m pip install --no-cache-dir numpy==2.5.4 pyBigWig==0.3.26
