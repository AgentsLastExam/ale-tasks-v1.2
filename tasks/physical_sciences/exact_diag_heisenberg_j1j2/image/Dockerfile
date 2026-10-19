FROM ghcr.io/astral-sh/uv:0.11.3 AS uv
FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

COPY --from=uv /uv /usr/local/bin/uv
COPY --chown=user:user assets/input/ /home/user/exact_diag_heisenberg_j1j2/base/input/

# Match the packages used by /usr/bin/python3.10 in the original Ubuntu VM.
# The verifier uses the ALE base's Python 3.12 and needs NumPy's trapezoid API.
RUN uv pip install --system --python /usr/bin/python3.10 numpy==2.2.6 scipy==1.15.3 \
    && uv pip install --system --python /usr/local/bin/python3 numpy==2.2.6 \
    && mkdir -p /home/user/exact_diag_heisenberg_j1j2/base/output \
    && chown -R user:user /home/user/exact_diag_heisenberg_j1j2
