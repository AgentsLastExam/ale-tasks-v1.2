FROM ghcr.io/agentslastexam/container-ubuntu22-base:0.1.0

# The original VM contains R 4.5.3 and its task dependencies. These staged
# files preserve their exact binaries; use Ubuntu's matching BLAS and ICU ABI.
RUN apt-get update && apt-get install -y --no-install-recommends \
    libblas3=3.10.0-2ubuntu1 liblapack3=3.10.0-2ubuntu1 \
    libicu70 libgfortran5 libtirpc3 libdeflate0 libreadline8 libpcre2-8-0 \
    && rm -rf /var/lib/apt/lists/*
COPY assets/r/ /
COPY --chown=user:user assets/input/ /home/user/public_health_mask_mandate_ratio/base/input/
COPY --chown=user:user assets/software/ /home/user/public_health_mask_mandate_ratio/base/software/
RUN mkdir -p /home/user/public_health_mask_mandate_ratio/base/output \
    && ln -s /usr/bin/Rscript /home/user/public_health_mask_mandate_ratio/base/software/Rscript \
    && chown -R user:user /home/user/public_health_mask_mandate_ratio/base
