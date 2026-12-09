FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# The scorer's Stim and SciPy at the solver's versions: Stim 1.15.0 builds the detector error
# models the circuit check compares (assets/reference_terms.json.gz was built with it), SciPy
# 1.18.1 runs the Fisher tests. v1.1 scored on its evaluation host with the same two.
RUN python3 -m pip install --no-cache-dir stim==1.15.0 numpy==2.5.2 scipy==1.18.1
