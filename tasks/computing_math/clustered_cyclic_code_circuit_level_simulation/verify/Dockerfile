FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

# The original host evaluator uses Stim and SciPy independently of the solver.
RUN python3 -m pip install --no-cache-dir stim==1.15.0 scipy==1.18.1 numpy==2.5.4
