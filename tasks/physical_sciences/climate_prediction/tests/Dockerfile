FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# The scorer needs only NumPy (v1.1's also used pandas, for the CSV, which the standard csv
# module now reads); it ran in the agent's uv environment.
RUN python3 -m pip install --no-cache-dir numpy==2.5.4
