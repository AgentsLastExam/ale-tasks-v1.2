FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY --from=uv /uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/cfr_game_theory_equilibrium/base/input/
COPY --chown=user:user assets/software/ /home/user/cfr_game_theory_equilibrium/base/software/

# The historical VM exposed NumPy to Python 3.10, but the agent's Python
# 3.12 import and offline task-runtime bootstrap both failed to find it.
RUN uv pip install --system --python /usr/bin/python3.10 numpy==1.26.4 \
    && mkdir -p /home/user/cfr_game_theory_equilibrium/base/output \
    && chown -R user:user /home/user/cfr_game_theory_equilibrium \
    && chmod 0755 /home/user/cfr_game_theory_equilibrium/base/software/*.sh
