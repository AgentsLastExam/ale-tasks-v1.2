FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# The scorer decodes masks with tifffile + imagecodecs (Pillow as fallback) and computes the Cell
# Tracking Challenge TRA measure with py-ctcmetrics 1.3.3; every dependency is pinned.
ENV OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 MKL_NUM_THREADS=1
RUN python3 -m pip install --no-cache-dir \
        numpy==2.5.4 pillow==12.3.0 tifffile==2026.11.16 imagecodecs==2026.11.11 scipy==1.18.1 \
        py-ctcmetrics==1.3.3 scikit-learn==1.9.1 pandas==3.1.1 joblib==1.6.0 threadpoolctl==3.8.0 \
        cloudpickle==3.1.3 narwhals==2.29.0 python-dateutil==4.0.0 tzdata==2026.6
