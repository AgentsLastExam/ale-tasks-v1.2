FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# The scorer's one dependency: jsonschema with its date-time format checker (rfc3339-validator),
# the versions the agent has.
RUN /opt/python/bin/python3 -m pip install --no-cache-dir \
        jsonschema==4.26.0 rfc3339-validator==0.1.4 attrs==26.1.0 \
        jsonschema-specifications==2025.9.1 referencing==0.37.0 rpds-py==2026.9.1 \
        typing-extensions==4.16.0
