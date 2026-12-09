FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# The scorer's model needs NetworkX 3.6.1 only (public_model.py refuses any other version: the
# contract's route tie order is that release's); everything else is the standard library.
RUN python3 -m pip install --no-cache-dir networkx==3.6.1
