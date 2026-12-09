FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# The replay needs what the agent's reconstruct.py uses, at the solver image's versions so the
# FBP and SSIM are computed by the same code: CPU PyTorch 2.11.0, NumPy, scikit-image and
# LEAP 1.26's CPU build (assets/leap, the solver image's files).
RUN python3 -m pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.11.0+cpu \
    && python3 -m pip install --no-cache-dir numpy==2.5.4 scipy==1.18.1 scikit-image==0.26.0
COPY --chown=root:root --chmod=0644 assets/leap/*.py /opt/python/lib/python3.12/site-packages/
COPY --chown=root:root --chmod=0755 assets/leap/libleapct.so /opt/python/lib/python3.12/site-packages/
RUN HOME=/tmp/smoke-home python3 -c "import torch, leaptorch, leapctype, skimage; print('verifier stack', torch.__version__, skimage.__version__)" \
    && rm -rf /tmp/smoke-home
