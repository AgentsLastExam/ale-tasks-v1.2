FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# The scorer reads the CSVs with pandas; the versions the agent's runtime pins.
RUN python3 -m pip install --no-cache-dir \
        numpy==1.26.4 pandas==2.2.3 python-dateutil==2.9.0.post0 pytz==2026.1.post1 six==1.17.0 tzdata==2026.1
