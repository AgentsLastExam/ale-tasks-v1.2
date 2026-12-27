FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.3

# The scorer: scikit-learn's ARI and NMI, Pillow to decode the candidate PNG, Matplotlib to render
# the submitted UMAP for the vision Judge, at the versions v1.1's evaluation host ran (its archived
# Judge evidence renders byte for byte with them), with their dependencies pinned.
RUN python3 -m pip install --no-cache-dir --no-deps \
        numpy==2.5.4 scipy==1.18.1 scikit-learn==1.9.1 joblib==1.6.0 threadpoolctl==3.8.0 \
        narwhals==2.29.0 cloudpickle==3.1.3 tzdata==2026.6 \
        matplotlib==3.11.2 contourpy==1.4.0 cycler==0.12.1 fonttools==4.67.0 kiwisolver==1.5.1 \
        packaging==26.3 pyparsing==3.3.3 python-dateutil==4.0.0 pillow==12.3.0 \
    && python3 -m pip check \
    && chown -R root:root /usr/local
