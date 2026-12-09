FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# The scorer is the standard library plus samtools and tabix (HTSlib 1.13, the solver's
# versions) for the delivered BAM and the VCF index; v1.1 checked neither. It runs them as
# nobody, in a subprocess with time and size limits (verify.py).
RUN apt-get update \
    && apt-get install -y --no-install-recommends samtools=1.13-4 tabix=1.13+ds-2build1 \
    && rm -rf /var/lib/apt/lists/*
