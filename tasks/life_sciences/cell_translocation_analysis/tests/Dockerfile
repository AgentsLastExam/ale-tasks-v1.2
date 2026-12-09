FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# score_outputs.py needs NumPy and SciPy's cKDTree; v1.1's scorer ran on the evaluation host.
RUN python3 -m pip install --no-cache-dir numpy==2.5.4 scipy==1.18.1
