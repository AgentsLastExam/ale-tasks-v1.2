FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# The v1.1 scorer needs NumPy and SciPy (solve_ivp, and ode's dop853 for the Cartesian replay);
# it ran on the evaluation host with these versions, which score the reference 1.
RUN python3 -m pip install --no-cache-dir numpy==2.5.4 scipy==1.18.1
