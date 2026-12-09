FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# The scorer compares molecules by InChIKey, so the verifier has RDKit of its own; v1.1 ran its
# verifier on the agent's machine, with the agent's interpreter and its import path.
RUN python3 -m pip install --no-cache-dir rdkit==2026.9.1 numpy==2.5.4
