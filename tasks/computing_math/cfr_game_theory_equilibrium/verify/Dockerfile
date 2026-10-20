FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

# The original scorer needs NumPy, while the solver's Python 3.12 deliberately
# lacks it to match the v1.1 agent-visible environment.
RUN python3 -m pip install --no-cache-dir numpy==1.26.4
