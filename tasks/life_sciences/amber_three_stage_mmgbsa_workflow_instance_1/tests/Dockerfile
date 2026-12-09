FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# The scorer's static shell reader needs pyparsing (3.3.3, the version v1.1's uv.lock pinned) and
# bash for `bash -n`; it reads the four delivered text files and nothing else.
RUN python3 -m pip install --no-cache-dir pyparsing==3.3.3
