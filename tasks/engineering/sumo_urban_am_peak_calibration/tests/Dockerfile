FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# The rerun needs the agent's simulator: eclipse-sumo 1.26.0 (v1.1's lock), whose wheel carries
# the sumo binary; gate 10's 1% tolerance assumes the identical build. The scorer itself is
# standard-library Python. SUMO runs as `user`, which the base already has.
RUN python3 -m pip install --no-cache-dir eclipse-sumo==1.26.0 \
    && python3 -c "import sumo, subprocess, pathlib; \
        b = pathlib.Path(sumo.__file__).parent / 'bin' / 'sumo'; \
        print(subprocess.run([str(b), '--version'], capture_output=True, text=True, check=True).stdout.splitlines()[0])"
