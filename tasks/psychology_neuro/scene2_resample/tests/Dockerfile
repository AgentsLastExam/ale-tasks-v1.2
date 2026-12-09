FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# verify_outputs.py reads NIfTI with nibabel and checks the PNG with Pillow; verify.py also uses
# Pillow to check the screenshot's format and size before the Judge sees it.
RUN python3 -m pip install --no-cache-dir numpy==2.5.4 nibabel==5.5.0 pillow==13.0.0
